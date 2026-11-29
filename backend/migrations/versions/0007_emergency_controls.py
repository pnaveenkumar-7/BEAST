"""Add the global emergency control state.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if "control_state" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "control_state",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("automation_paused", sa.Boolean, nullable=False),
        sa.Column("disabled_tool_categories", sa.JSON, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.String(36), nullable=True),
    )
    op.execute(
        sa.text(
            "INSERT INTO control_state "
            "(id, automation_paused, disabled_tool_categories, updated_at, updated_by) "
            "VALUES ('GLOBAL', 0, '[]', CURRENT_TIMESTAMP, NULL)"
        )
    )


def downgrade() -> None:
    if "control_state" not in sa.inspect(op.get_bind()).get_table_names():
        return
    op.drop_table("control_state")
