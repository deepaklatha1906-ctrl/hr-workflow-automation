"""Checkpoint persistence test: resume from a new session/connection."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.engine import approve_approval
from app.core.constants import ACTION_DOCUMENT_CHANGE, ApprovalStatus, WorkflowStatus
from app.core.errors import WorkflowConflict
from app.models.approval import Approval
from app.models.user import User
from app.orchestrator.service import resume_approval_workflow, start_approval_workflow
from tests.conftest import ADMIN_EMAIL


def test_checkpoint_survives_a_new_session(seeded_db: Session, tmp_path: Path) -> None:
    checkpoint_file = tmp_path / "restart_checkpoints.db"
    calls: list[dict] = []

    def handler(_db: Session, _approval: Approval, payload: dict) -> dict:
        calls.append(payload)
        return {"saved": True}

    handlers = {ACTION_DOCUMENT_CHANGE: handler}
    admin = seeded_db.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert admin is not None

    run, approval = start_approval_workflow(
        seeded_db,
        workflow_type="document_change",
        action_type=ACTION_DOCUMENT_CHANGE,
        payload={"title": "Persisted change"},
        requested_by_agent="hr_operations",
        requested_by_user_id=admin.id,
        checkpoint_path=checkpoint_file,
        handlers=handlers,
    )
    thread_id = run.thread_id
    approval_id = approval.id
    assert approval.status == ApprovalStatus.PENDING
    assert checkpoint_file.exists()
    assert checkpoint_file.stat().st_size > 0
    assert calls == []

    # Simulate a process restart: a brand-new SQLAlchemy session and a new
    # checkpointer connection read the persisted thread state.
    engine = seeded_db.get_bind()
    fresh = Session(bind=engine, expire_on_commit=False)
    try:
        fresh_admin = fresh.scalar(select(User).where(User.email == ADMIN_EMAIL))
        fresh_approval = fresh.get(Approval, approval_id)
        assert fresh_admin is not None
        assert fresh_approval is not None

        approve_approval(fresh, fresh_approval, user=fresh_admin, comment="Approved after restart")
        fresh.commit()

        resumed = resume_approval_workflow(
            fresh,
            thread_id=thread_id,
            resume_value={"approval_id": approval_id, "decision": "approved"},
            checkpoint_path=checkpoint_file,
            handlers=handlers,
        )

        assert resumed.status == WorkflowStatus.COMPLETED
        assert calls == [{"title": "Persisted change"}]

        # The workflow is terminal, so a second resume is a conflict.
        with pytest.raises(WorkflowConflict):
            resume_approval_workflow(
                fresh,
                thread_id=thread_id,
                resume_value={"approval_id": approval_id, "decision": "approved"},
                checkpoint_path=checkpoint_file,
                handlers=handlers,
            )
    finally:
        fresh.close()
