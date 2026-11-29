"""complete phase two learning fields

Revision ID: b7c2d4e6f891
Revises: f6285d9851d5
Create Date: 2026-11-28 13:47:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7c2d4e6f891"
down_revision: Union[str, None] = "f6285d9851d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mutun_progress", sa.Column("record_date", sa.Date(), nullable=True))
    op.execute("UPDATE mutun_progress SET record_date = date(created_at) WHERE record_date IS NULL")
    with op.batch_alter_table("mutun_progress") as batch_op:
        batch_op.alter_column("record_date", existing_type=sa.Date(), nullable=False)
    op.create_index("ix_mutun_progress_record_date", "mutun_progress", ["record_date"], unique=False)
    op.add_column("curriculum_lessons", sa.Column("daily_benefit", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("curriculum_lessons", "daily_benefit")
    op.drop_index("ix_mutun_progress_record_date", table_name="mutun_progress")
    with op.batch_alter_table("mutun_progress") as batch_op:
        batch_op.drop_column("record_date")
