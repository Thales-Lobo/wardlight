"""SQLModel table definitions. Every change needs an Alembic migration (a test compares them)."""

from datetime import datetime
from typing import Any, ClassVar

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class AccountRow(SQLModel, table=True):
    """`accounts`: Riot accounts registered by the player."""

    __tablename__: ClassVar[str] = "accounts"
    __table_args__ = (
        sa.UniqueConstraint(
            "game_name", "tag_line", "platform", name="uq_accounts_riot_id_platform"
        ),
        sa.UniqueConstraint("puuid", name="uq_accounts_puuid"),
    )

    id: int | None = Field(default=None, primary_key=True)
    game_name: str = Field(max_length=16)
    tag_line: str = Field(max_length=5)
    platform: str = Field(max_length=8)
    puuid: str | None = Field(default=None, max_length=128)
    active: bool = Field(default=False, sa_column_kwargs={"server_default": sa.false()})
    created_at: datetime = Field(sa_type=sa.DateTime(timezone=True))


class SettingRow(SQLModel, table=True):
    """`settings`: non-secret user settings as JSON values."""

    __tablename__: ClassVar[str] = "settings"

    key: str = Field(primary_key=True, max_length=128)
    value: Any = Field(sa_type=sa.JSON)
    updated_at: datetime = Field(sa_type=sa.DateTime(timezone=True))


class RecordingRow(SQLModel, table=True):
    """`recordings`: index of recorded games in the data directory."""

    __tablename__: ClassVar[str] = "recordings"

    id: int | None = Field(default=None, primary_key=True)
    file_name: str = Field(max_length=255, sa_column_kwargs={"unique": True})
    created_at: datetime = Field(sa_type=sa.DateTime(timezone=True))
    duration_s: float
    size_bytes: int
    anonymized: bool = Field(default=False)
    game_version: str | None = Field(default=None, max_length=32)
