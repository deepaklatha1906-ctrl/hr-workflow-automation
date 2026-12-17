"""Add employee feedback columns to tickets.

Revision ID: 8c2d4e6f9a01
Revises: 4f1a2b7c9d10
Create Date: 2026-12-12 10:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8c2d4e6f9a01"
down_revision: str | None = "4f1a2b7c9d10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tickets",
        sa.Column("employee_feedback_decision", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "tickets", sa.Column("employee_feedback", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    with op.batch_alter_table("tickets", schema=None) as batch_op:
        batch_op.drop_column("employee_feedback")
        batch_op.drop_column("employee_feedback_decision")
