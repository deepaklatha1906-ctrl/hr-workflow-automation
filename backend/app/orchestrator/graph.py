"""Build the approval-gated LangGraph state machine."""

from __future__ import annotations

from collections.abc import Mapping

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.orchestrator.handlers import ActionHandler
from app.orchestrator.nodes import (
    make_apply_node,
    make_await_approval_node,
    make_finalize_node,
    make_request_approval_node,
)
from app.orchestrator.state import ApprovalWorkflowState


def build_approval_graph(
    *,
    db: Session,
    checkpointer: BaseCheckpointSaver,
    handlers: Mapping[str, ActionHandler] | None = None,
):
    """Compile the generic approval workflow.

    The graph is rebuilt per invocation on purpose: nodes close over the
    request-scoped SQLAlchemy session while the checkpointer persists the
    thread state in its own SQLite file.
    """
    builder = StateGraph(ApprovalWorkflowState)
    builder.add_node("request_approval", make_request_approval_node(db))
    builder.add_node("await_approval", make_await_approval_node(db))
    builder.add_node("apply", make_apply_node(db, dict(handlers or {})))
    builder.add_node("finalize", make_finalize_node(db))
    builder.set_entry_point("request_approval")
    builder.add_edge("request_approval", "await_approval")
    builder.add_edge("await_approval", "apply")
    builder.add_edge("apply", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=checkpointer)
