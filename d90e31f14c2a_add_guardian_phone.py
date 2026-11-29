"""add guardian phone and automatic parent links

Revision ID: d90e31f14c2a
Revises: c8274a9d1f30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d90e31f14c2a"
down_revision: Union[str, None] = "c8274a9d1f30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("user_profiles", sa.Column("guardian_phone", sa.String(length=32), nullable=True))
    op.create_index("ix_user_profiles_guardian_phone", "user_profiles", ["guardian_phone"])
    op.create_index("ix_user_profiles_phone", "user_profiles", ["phone"])
    op.add_column(
        "parent_student_links",
        sa.Column("auto_linked", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("parent_student_links", "auto_linked")
    op.drop_index("ix_user_profiles_phone", table_name="user_profiles")
    op.drop_index("ix_user_profiles_guardian_phone", table_name="user_profiles")
    op.drop_column("user_profiles", "guardian_phone")
