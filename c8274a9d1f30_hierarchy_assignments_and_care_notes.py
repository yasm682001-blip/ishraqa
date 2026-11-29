"""add multi-unit supervisor assignments and care notes

Revision ID: c8274a9d1f30
Revises: 58a4c1d9e207
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c8274a9d1f30"
down_revision: Union[str, None] = "58a4c1d9e207"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "unit_supervisor_assignments",
        sa.Column("unit_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("device_id", sa.String(length=120), nullable=True),
        sa.Column("sync_version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["unit_id"], ["organizational_units.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["user_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("unit_id", "user_id", name="uq_unit_supervisor_assignment"),
    )
    op.create_index("ix_unit_supervisor_assignments_unit_id", "unit_supervisor_assignments", ["unit_id"])
    op.create_index("ix_unit_supervisor_assignments_user_id", "unit_supervisor_assignments", ["user_id"])

    op.create_table(
        "care_notes",
        sa.Column("unit_id", sa.String(length=36), nullable=False),
        sa.Column("youth_id", sa.String(length=36), nullable=True),
        sa.Column("sender_id", sa.String(length=36), nullable=False),
        sa.Column("recipient_id", sa.String(length=36), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("device_id", sa.String(length=120), nullable=True),
        sa.Column("sync_version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["unit_id"], ["organizational_units.id"]),
        sa.ForeignKeyConstraint(["youth_id"], ["user_profiles.id"]),
        sa.ForeignKeyConstraint(["sender_id"], ["user_profiles.id"]),
        sa.ForeignKeyConstraint(["recipient_id"], ["user_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_care_notes_unit_id", "care_notes", ["unit_id"])
    op.create_index("ix_care_notes_recipient_status", "care_notes", ["recipient_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_care_notes_recipient_status", table_name="care_notes")
    op.drop_index("ix_care_notes_unit_id", table_name="care_notes")
    op.drop_table("care_notes")
    op.drop_index("ix_unit_supervisor_assignments_user_id", table_name="unit_supervisor_assignments")
    op.drop_index("ix_unit_supervisor_assignments_unit_id", table_name="unit_supervisor_assignments")
    op.drop_table("unit_supervisor_assignments")
