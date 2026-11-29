"""Add the scheduled workflow table.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if "scheduled_jobs" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "scheduled_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "owner_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("schedule", sa.String(160), nullable=False),
        sa.Column("task_template", sa.JSON, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_scheduled_jobs_owner_id", "scheduled_jobs", ["owner_id"])
    op.create_index("ix_scheduled_jobs_enabled", "scheduled_jobs", ["enabled"])
    op.create_index("ix_scheduled_jobs_next_run_at", "scheduled_jobs", ["next_run_at"])


def downgrade() -> None:
    if "scheduled_jobs" not in sa.inspect(op.get_bind()).get_table_names():
        return
    op.drop_index("ix_scheduled_jobs_next_run_at", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_enabled", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_owner_id", table_name="scheduled_jobs")
    op.drop_table("scheduled_jobs")
