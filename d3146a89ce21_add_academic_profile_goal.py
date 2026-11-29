"""add academic profile goal

Revision ID: d3146a89ce21
Revises: f6285d9851d5
Create Date: 2026-11-29 10:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d3146a89ce21"
down_revision: Union[str, None] = "b7c2d4e6f891"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("academic_profiles", sa.Column("goal_for_season", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("academic_profiles", "goal_for_season")
