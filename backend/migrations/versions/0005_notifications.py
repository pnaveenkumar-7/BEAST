"""Add notification delivery metadata and web push subscriptions.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def _indexes(table: str) -> set[str]:
    return {index["name"] for index in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())

    if "push_subscriptions" not in tables:
        op.create_table(
            "push_subscriptions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column(
                "owner_id",
                sa.String(36),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("endpoint", sa.String(2048), nullable=False, unique=True),
            sa.Column("p256dh_key", sa.String(255), nullable=False),
            sa.Column("auth_secret", sa.String(255), nullable=False),
            sa.Column("enabled", sa.Boolean, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "ix_push_subscriptions_owner_id", "push_subscriptions", ["owner_id"]
        )
        op.create_index(
            "ix_push_subscriptions_endpoint", "push_subscriptions", ["endpoint"], unique=True
        )

    if "notifications" in tables:
        columns = _columns("notifications")
        if "source_id" not in columns:
            op.add_column("notifications", sa.Column("source_id", sa.String(36), nullable=True))
        if "delivered_at" not in columns:
            op.add_column(
                "notifications",
                sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
            )
        if "push_status" not in columns:
            op.add_column(
                "notifications",
                sa.Column("push_status", sa.String(32), nullable=False, server_default="PENDING"),
            )
        if "delivery_error" not in columns:
            op.add_column(
                "notifications", sa.Column("delivery_error", sa.String(80), nullable=True)
            )

        indexes = _indexes("notifications")
        if "ix_notifications_source_id" not in indexes:
            op.create_index("ix_notifications_source_id", "notifications", ["source_id"])
        if "ix_notifications_push_status" not in indexes:
            op.create_index("ix_notifications_push_status", "notifications", ["push_status"])

    if "reminders" in tables and "notified_at" not in _columns("reminders"):
        op.add_column(
            "reminders", sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())

    if "reminders" in tables and "notified_at" in _columns("reminders"):
        op.drop_column("reminders", "notified_at")

    if "notifications" in tables:
        columns = _columns("notifications")
        indexes = _indexes("notifications")
        if "ix_notifications_push_status" in indexes:
            op.drop_index("ix_notifications_push_status", table_name="notifications")
        if "ix_notifications_source_id" in indexes:
            op.drop_index("ix_notifications_source_id", table_name="notifications")
        for column in ("delivery_error", "push_status", "delivered_at", "source_id"):
            if column in columns:
                op.drop_column("notifications", column)

    if "push_subscriptions" in tables:
        op.drop_table("push_subscriptions")
