"""Initial schema: accounts, settings, recordings (M1).

Revision ID: 0001
Revises:
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the M1 tables."""
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("game_name", sa.String(length=16), nullable=False),
        sa.Column("tag_line", sa.String(length=5), nullable=False),
        sa.Column("platform", sa.String(length=8), nullable=False),
        sa.Column("puuid", sa.String(length=128), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "game_name", "tag_line", "platform", name="uq_accounts_riot_id_platform"
        ),
        sa.UniqueConstraint("puuid", name="uq_accounts_puuid"),
    )
    op.create_table(
        "settings",
        sa.Column("key", sa.String(length=128), primary_key=True),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "recordings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("file_name", sa.String(length=255), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_s", sa.Float(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("anonymized", sa.Boolean(), nullable=False),
        sa.Column("game_version", sa.String(length=32), nullable=True),
    )


def downgrade() -> None:
    """Drop the M1 tables."""
    op.drop_table("recordings")
    op.drop_table("settings")
    op.drop_table("accounts")
