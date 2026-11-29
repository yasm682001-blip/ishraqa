"""add youth growth records

Revision ID: e4129d56bc03
Revises: d3146a89ce21
Create Date: 2026-11-29 10:34:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4129d56bc03"
down_revision: Union[str, None] = "d3146a89ce21"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "youth_growth_records",
        sa.Column("youth_id", sa.String(length=36), nullable=False),
        sa.Column("track", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("achieved_on", sa.Date(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("device_id", sa.String(length=120), nullable=True),
        sa.Column("sync_version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["youth_id"], ["user_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_youth_growth_records_youth_id"),
        "youth_growth_records",
        ["youth_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_youth_growth_records_track"),
        "youth_growth_records",
        ["track"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_youth_growth_records_track"), table_name="youth_growth_records")
    op.drop_index(op.f("ix_youth_growth_records_youth_id"), table_name="youth_growth_records")
    op.drop_table("youth_growth_records")
