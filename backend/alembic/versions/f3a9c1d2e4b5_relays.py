"""Add relays."""

from alembic import context, op
import sqlalchemy as sa

revision = "f3a9c1d2e4b5"
down_revision = "e5b2c8d4a1f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.get_x_argument(as_dictionary=True).get("restore_backup") == "true":
        # A dump from before this revision has no relay table for pg_restore to clean.
        op.execute("DROP TABLE IF EXISTS relays")
    op.create_table(
        "relays",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(32), nullable=False, unique=True),
        sa.Column("domain", sa.String(253), nullable=False, unique=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("ping_secret", sa.String(), nullable=False),
        sa.Column("install_token", sa.String(), unique=True),
        sa.Column("install_token_expires_at", sa.DateTime(timezone=True)),
        sa.Column("installed_at", sa.DateTime(timezone=True)),
        sa.Column("dns_ready_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("resolved_ips", sa.String(), nullable=False),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("last_check_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.String()),
        sa.Column("caa_status", sa.String()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("relays")
