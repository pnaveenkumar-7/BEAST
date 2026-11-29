"""Add enrolment codes and agent jobs.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing = set(inspector.get_table_names())

    if "enrolment_codes" not in existing:
        op.create_table(
            "enrolment_codes",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("code_hash", sa.String(64), nullable=False),
            sa.Column("created_by", sa.String(36), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="CASCADE"),
        )
        op.create_index(
            "ix_enrolment_codes_code_hash", "enrolment_codes", ["code_hash"], unique=True
        )
        op.create_index("ix_enrolment_codes_created_by", "enrolment_codes", ["created_by"])
        op.create_index("ix_enrolment_codes_expires_at", "enrolment_codes", ["expires_at"])

    if "agent_jobs" not in existing:
        op.create_table(
            "agent_jobs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("task_id", sa.String(36), nullable=False),
            sa.Column("device_id", sa.String(36), nullable=False),
            sa.Column("status", sa.String(40), nullable=False),
            sa.Column("attempts", sa.Integer, nullable=False),
            sa.Column("payload_json", sa.JSON, nullable=False),
            sa.Column("result_json", sa.JSON, nullable=True),
            sa.Column("error", sa.Text, nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="CASCADE"),
        )
        op.create_index("ix_agent_jobs_task_id", "agent_jobs", ["task_id"])
        op.create_index("ix_agent_jobs_device_id", "agent_jobs", ["device_id"])
        op.create_index("ix_agent_jobs_status", "agent_jobs", ["status"])


def downgrade() -> None:
    op.drop_table("agent_jobs")
    op.drop_table("enrolment_codes")
