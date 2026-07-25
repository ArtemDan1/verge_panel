"""warp domains

Revision ID: 8f4e2c1a9b3d
Revises: c0e0d13c9f9b
Create Date: 2026-07-03 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8f4e2c1a9b3d'
down_revision: Union[str, Sequence[str], None] = 'c0e0d13c9f9b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "warp_domains",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("suffix", sa.String(), nullable=False),
    )
    op.create_index("ix_warp_domains_suffix", "warp_domains", ["suffix"], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_warp_domains_suffix", table_name="warp_domains")
    op.drop_table("warp_domains")
