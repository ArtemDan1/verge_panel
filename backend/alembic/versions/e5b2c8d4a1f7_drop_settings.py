"""drop settings table: domain now comes only from env

Revision ID: e5b2c8d4a1f7
Revises: d1a7f3b90c42
Create Date: 2026-11-28 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e5b2c8d4a1f7'
down_revision: Union[str, Sequence[str], None] = 'd1a7f3b90c42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # IF EXISTS: a restored pre-migration dump may or may not carry the table.
    op.execute("DROP TABLE IF EXISTS settings")


def downgrade() -> None:
    op.create_table(
        'settings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('domain', sa.String(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
