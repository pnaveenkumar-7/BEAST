"""Add workflow run history and FCM registration state.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())

    if "scheduled_jobs" in tables:
        existing_indexes = {
            index["name"] for index in inspector.get_indexes("scheduled_jobs")
        }
        if "ix_scheduled_jobs_enabled" not in existing_indexes:
            op.create_index(
                "ix_scheduled_jobs_enabled", "scheduled_jobs", ["enabled"], unique=False
            )
        if "ix_scheduled_jobs_next_run_at" not in existing_indexes:
            op.create_index(
                "ix_scheduled_jobs_next_run_at",
                "scheduled_jobs",
                ["next_run_at"],
                unique=False,
            )

    if "workflow_runs" not in tables:
        op.create_table(
            "workflow_runs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column(
                "workflow_id",
                sa.String(36),
                sa.ForeignKey("scheduled_jobs.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column(
                "owner_id",
                sa.String(36),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column(
                "task_id",
                sa.String(36),
                sa.ForeignKey("tasks.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column("run_number", sa.Integer, nullable=False),
            sa.Column("status", sa.String(40), nullable=False, index=True),
            sa.Column("correlation_id", sa.String(36), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("workflow_id", "run_number", name="uq_workflow_run_number"),
        )

    if "fcm_tokens" not in tables:
        op.create_table(
            "fcm_tokens",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column(
                "owner_id",
                sa.String(36),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("token_hash", sa.String(64), nullable=False, unique=True, index=True),
            sa.Column("token", sa.String(4096), nullable=False),
            sa.Column("device_label", sa.String(120), nullable=True),
            sa.Column("enabled", sa.Boolean, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("owner_id", "token_hash", name="uq_fcm_token_owner_hash"),
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "fcm_tokens" in tables:
        op.drop_table("fcm_tokens")
    if "workflow_runs" in tables:
        op.drop_table("workflow_runs")
    if "scheduled_jobs" in tables:
        existing_indexes = {
            index["name"] for index in inspector.get_indexes("scheduled_jobs")
        }
        if "ix_scheduled_jobs_next_run_at" in existing_indexes:
            op.drop_index("ix_scheduled_jobs_next_run_at", table_name="scheduled_jobs")
        if "ix_scheduled_jobs_enabled" in existing_indexes:
            op.drop_index("ix_scheduled_jobs_enabled", table_name="scheduled_jobs")
