"""client traffic fields

Revision ID: c0e0d13c9f9b
Revises: 3ba402ca2015
Create Date: 2026-07-03 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c0e0d13c9f9b'
down_revision: Union[str, Sequence[str], None] = '3ba402ca2015'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("clients", sa.Column("traffic_limit_bytes", sa.BigInteger(), nullable=True))
    op.add_column("clients", sa.Column("used_bytes", sa.BigInteger(), nullable=False, server_default="0"))
    op.add_column("clients", sa.Column("total_bytes", sa.BigInteger(), nullable=False, server_default="0"))
    op.add_column("clients", sa.Column("period_days", sa.Integer(), nullable=False, server_default="30"))
    op.add_column("clients", sa.Column("period_started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.add_column("clients", sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    """Downgrade schema."""
    for col in ("auto_renew", "period_started_at", "period_days", "total_bytes", "used_bytes", "traffic_limit_bytes"):
        op.drop_column("clients", col)
