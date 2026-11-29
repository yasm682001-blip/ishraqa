"""Add daily Zad, educational resources, and review history.

Revision ID: a8f3c9b12d6e
Revises: 67db1ec8015e
Create Date: 2026-11-28 12:20:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a8f3c9b12d6e"
down_revision: Union[str, None] = "67db1ec8015e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "zad_daily_items",
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("domain_id", sa.String(length=36), nullable=False),
        sa.Column("stage_id", sa.String(length=36), nullable=True),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("main_text", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("practical_application", sa.Text(), nullable=True),
        sa.Column("verified_source", sa.String(length=500), nullable=True),
        sa.Column("hadith_grade", sa.String(length=120), nullable=True),
        sa.Column("points_reward", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(["domain_id"], ["domains.id"]),
        sa.ForeignKeyConstraint(["stage_id"], ["educational_stages.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_zad_daily_items_target_date", "zad_daily_items", ["target_date"])
    op.create_index("ix_zad_daily_items_domain_id", "zad_daily_items", ["domain_id"])
    op.create_index("ix_zad_daily_items_stage_id", "zad_daily_items", ["stage_id"])
    op.create_index("ix_zad_daily_items_content_type", "zad_daily_items", ["content_type"])
    op.create_index("ix_zad_daily_items_status", "zad_daily_items", ["status"])

    op.create_table(
        "zad_completions",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("zad_item_id", sa.String(length=36), nullable=False),
        sa.Column("reflection_answer", sa.Text(), nullable=True),
        sa.Column("share_with_educator", sa.Boolean(), nullable=False),
        sa.Column("challenge_note", sa.Text(), nullable=True),
        sa.Column("is_favorite", sa.Boolean(), nullable=False),
        sa.Column("is_completed", sa.Boolean(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("educator_verified", sa.Boolean(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user_profiles.id"]),
        sa.ForeignKeyConstraint(["zad_item_id"], ["zad_daily_items.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "zad_item_id", name="uq_zad_completion_user_item"),
    )
    op.create_index("ix_zad_completions_user_id", "zad_completions", ["user_id"])
    op.create_index("ix_zad_completions_zad_item_id", "zad_completions", ["zad_item_id"])

    op.create_table(
        "educational_resources",
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("domain_id", sa.String(length=36), nullable=False),
        sa.Column("stage_id", sa.String(length=36), nullable=True),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("external_url", sa.String(length=1000), nullable=True),
        sa.Column("storage_key", sa.String(length=64), nullable=True),
        sa.Column("author", sa.String(length=160), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(["domain_id"], ["domains.id"]),
        sa.ForeignKeyConstraint(["stage_id"], ["educational_stages.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_educational_resources_domain_id", "educational_resources", ["domain_id"])
    op.create_index("ix_educational_resources_stage_id", "educational_resources", ["stage_id"])
    op.create_index("ix_educational_resources_resource_type", "educational_resources", ["resource_type"])
    op.create_index("ix_educational_resources_status", "educational_resources", ["status"])

    op.create_table(
        "review_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("target_type", sa.String(length=24), nullable=False),
        sa.Column("target_id", sa.String(length=36), nullable=False),
        sa.Column("reviewer_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reviewer_id"], ["user_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_review_logs_target_type", "review_logs", ["target_type"])
    op.create_index("ix_review_logs_target_id", "review_logs", ["target_id"])


def downgrade() -> None:
    op.drop_index("ix_review_logs_target_id", table_name="review_logs")
    op.drop_index("ix_review_logs_target_type", table_name="review_logs")
    op.drop_table("review_logs")
    op.drop_index("ix_educational_resources_status", table_name="educational_resources")
    op.drop_index("ix_educational_resources_resource_type", table_name="educational_resources")
    op.drop_index("ix_educational_resources_stage_id", table_name="educational_resources")
    op.drop_index("ix_educational_resources_domain_id", table_name="educational_resources")
    op.drop_table("educational_resources")
    op.drop_index("ix_zad_completions_zad_item_id", table_name="zad_completions")
    op.drop_index("ix_zad_completions_user_id", table_name="zad_completions")
    op.drop_table("zad_completions")
    op.drop_index("ix_zad_daily_items_status", table_name="zad_daily_items")
    op.drop_index("ix_zad_daily_items_content_type", table_name="zad_daily_items")
    op.drop_index("ix_zad_daily_items_stage_id", table_name="zad_daily_items")
    op.drop_index("ix_zad_daily_items_domain_id", table_name="zad_daily_items")
    op.drop_index("ix_zad_daily_items_target_date", table_name="zad_daily_items")
    op.drop_table("zad_daily_items")
