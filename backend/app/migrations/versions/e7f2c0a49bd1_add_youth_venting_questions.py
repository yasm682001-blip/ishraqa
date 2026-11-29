"""add private youth venting and questions"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e7f2c0a49bd1"
down_revision: Union[str, None] = "d90e31f14c2a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "youth_venting_questions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("device_id", sa.String(length=120), nullable=True),
        sa.Column("sync_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("user_profiles.id"), nullable=False),
        sa.Column("unit_id", sa.String(length=36), sa.ForeignKey("organizational_units.id"), nullable=False),
        sa.Column("client_sync_id", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_anonymous", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("reply", sa.Text(), nullable=True),
        sa.Column("replied_by", sa.String(length=36), sa.ForeignKey("user_profiles.id"), nullable=True),
        sa.Column("replied_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "client_sync_id", name="uq_youth_venting_client_sync"),
    )
    op.create_index("ix_youth_venting_questions_user_id", "youth_venting_questions", ["user_id"])
    op.create_index("ix_youth_venting_questions_category", "youth_venting_questions", ["category"])
    op.create_index("ix_youth_venting_questions_status", "youth_venting_questions", ["status"])
    op.create_index(
        "ix_youth_venting_unit_status_created",
        "youth_venting_questions",
        ["unit_id", "status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_youth_venting_unit_status_created", table_name="youth_venting_questions")
    op.drop_index("ix_youth_venting_questions_status", table_name="youth_venting_questions")
    op.drop_index("ix_youth_venting_questions_category", table_name="youth_venting_questions")
    op.drop_index("ix_youth_venting_questions_user_id", table_name="youth_venting_questions")
    op.drop_table("youth_venting_questions")
