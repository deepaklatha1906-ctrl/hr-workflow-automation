"""Policy RAG Q&A endpoint for Employee Relations (P4)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.rag.retriever import answer_policy_question, format_citations_for_display
from app.schemas.ticket import PolicyAskRequest, PolicyAskResponse

router = APIRouter(prefix="/policies", tags=["policies"])


@router.post(
    "/ask",
    response_model=PolicyAskResponse,
    summary="Ask a policy question (RAG with citations)",
)
def ask_policy(
    body: PolicyAskRequest,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> PolicyAskResponse:
    """Answer a policy question using the local Chroma + MiniLM RAG pipeline.

    Returns a grounded answer with citations showing source file, page,
    section, and relevance score.
    """
    result = answer_policy_question(body.question)
    citations = format_citations_for_display(result.citations)

    return PolicyAskResponse(
        answer=result.answer,
        citations=citations,
        grounded=result.citations.__len__() > 0,
        query=result.query,
        top_k=result.top_k,
    )