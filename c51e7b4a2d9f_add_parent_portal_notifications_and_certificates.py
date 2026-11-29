"""Add parent portal, notifications, and certificates.

Revision ID: c51e7b4a2d9f
Revises: a8f3c9b12d6e
Create Date: 2026-11-28 12:45:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c51e7b4a2d9f"
down_revision: Union[str, None] = "a8f3c9b12d6e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "parent_student_links",
        sa.Column("parent_id", sa.String(length=36), nullable=False),
        sa.Column("student_id", sa.String(length=36), nullable=False),
        sa.Column("link_code", sa.String(length=12), nullable=False),
        sa.Column("relationship", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(["parent_id"], ["user_profiles.id"]),
        sa.ForeignKeyConstraint(["student_id"], ["user_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("parent_id", "student_id", name="uq_parent_student_link"),
    )
    op.create_index("ix_parent_student_links_parent_status", "parent_student_links", ["parent_id", "status"])
    op.create_index("ix_parent_student_links_student_status", "parent_student_links", ["student_id", "status"])

    op.create_table(
        "parent_messages",
        sa.Column("parent_id", sa.String(length=36), nullable=False),
        sa.Column("educator_id", sa.String(length=36), nullable=False),
        sa.Column("student_id", sa.String(length=36), nullable=False),
        sa.Column("sender_id", sa.String(length=36), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_absence_request", sa.Boolean(), nullable=False),
        sa.Column("absence_date", sa.Date(), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(["educator_id"], ["user_profiles.id"]),
        sa.ForeignKeyConstraint(["parent_id"], ["user_profiles.id"]),
        sa.ForeignKeyConstraint(["sender_id"], ["user_profiles.id"]),
        sa.ForeignKeyConstraint(["student_id"], ["user_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_parent_messages_conversation",
        "parent_messages",
        ["parent_id", "student_id", "created_at"],
    )

    op.create_table(
        "notifications",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("action_url", sa.String(length=500), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["user_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index(
        "ix_notifications_user_read_created",
        "notifications",
        ["user_id", "is_read", "created_at"],
    )

    op.create_table(
        "certificates_issued",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("issued_by", sa.String(length=36), nullable=False),
        sa.Column("verification_code", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(["issued_by"], ["user_profiles.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["user_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_certificates_issued_user_id", "certificates_issued", ["user_id"])
    op.create_index(
        "ix_certificates_issued_verification_code",
        "certificates_issued",
        ["verification_code"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_certificates_issued_verification_code", table_name="certificates_issued")
    op.drop_index("ix_certificates_issued_user_id", table_name="certificates_issued")
    op.drop_table("certificates_issued")
    op.drop_index("ix_notifications_user_read_created", table_name="notifications")
    op.drop_index("ix_notifications_user_id", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_parent_messages_conversation", table_name="parent_messages")
    op.drop_table("parent_messages")
    op.drop_index("ix_parent_student_links_student_status", table_name="parent_student_links")
    op.drop_index("ix_parent_student_links_parent_status", table_name="parent_student_links")
    op.drop_table("parent_student_links")
