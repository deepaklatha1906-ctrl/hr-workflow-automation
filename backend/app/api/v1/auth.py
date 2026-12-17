"""Authentication endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.audit.service import record_audit
from app.core.rate_limit import login_rate_limit
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse, UserSummary

router = APIRouter(prefix="/auth", tags=["auth"])

# A real bcrypt hash of a throwaway value. Verifying against it for unknown
# emails keeps the login response time roughly uniform.
_DUMMY_PASSWORD_HASH = "$2b$12$xP4q8V3Xb6Vcrsm9Eh4MqeM/KK2R.s5sLTfQIROJR/NeDWyG./mFO"


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(login_rate_limit)],
    summary="Log in with an HR account",
)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    user = db.scalar(select(User).where(func.lower(User.email) == payload.email.lower()))
    # Always run a bcrypt verification, even for unknown emails.
    password_ok = verify_password(
        payload.password,
        user.hashed_password if user else _DUMMY_PASSWORD_HASH,
    )
    if user is None or not password_ok:
        record_audit(
            db,
            action="auth.login.failed",
            entity_type="user",
            entity_id=user.id if user else None,
            details={"email": payload.email, "reason": "invalid_credentials"},
            ip_address=_client_ip(request),
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        record_audit(
            db,
            action="auth.login.failed",
            actor_user_id=user.id,
            actor_role=user.role.value,
            entity_type="user",
            entity_id=user.id,
            details={"email": user.email, "reason": "inactive_account"},
            ip_address=_client_ip(request),
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive",
        )

    user.last_login_at = datetime.now(timezone.utc)
    record_audit(
        db,
        action="auth.login",
        actor_user_id=user.id,
        actor_role=user.role.value,
        entity_type="user",
        entity_id=user.id,
        details={"email": user.email},
        ip_address=_client_ip(request),
    )
    db.commit()
    db.refresh(user)

    token, expires_in = create_access_token(subject=user.id, role=user.role.value)
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserSummary.model_validate(user),
    )


@router.get("/me", response_model=UserSummary, summary="Current user profile")
def me(current_user: User = Depends(get_current_user)) -> UserSummary:
    return UserSummary.model_validate(current_user)
