"""Add the employee self-service role to the user_role enum.

Revision ID: 4f1a2b7c9d10
Revises: 760bd75ba386
Create Date: 2026-12-12 09:00:00.000000

SQLite stores the enum as VARCHAR plus a CHECK constraint, so the users
table is rebuilt through Alembic batch mode.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4f1a2b7c9d10"
down_revision: str | None = "760bd75ba386"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _role_enum(*values: str) -> sa.Enum:
    return sa.Enum(
        *values,
        name="user_role",
        native_enum=False,
        create_constraint=True,
        length=32,
    )


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column(
            "role",
            existing_type=sa.String(length=32),
            type_=_role_enum("hr_admin", "hr_executive", "employee"),
            existing_nullable=False,
        )


def downgrade() -> None:
    # The employee login has no representation in the old enum; keep the
    # account usable by demoting it to the HR executive role first.
    op.execute("UPDATE users SET role = 'hr_executive' WHERE role = 'employee'")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column(
            "role",
            existing_type=_role_enum("hr_admin", "hr_executive", "employee"),
            type_=_role_enum("hr_admin", "hr_executive"),
            existing_nullable=False,
        )
