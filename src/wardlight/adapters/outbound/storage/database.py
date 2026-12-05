"""SQLite engine, sessions and migrations."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
DATABASE_FILE = "wardlight.sqlite3"


def _configure_connection(connection: Any, _record: object) -> None:
    """Per-connection SQLite settings: foreign keys, WAL journal, wait on locks."""
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


def alembic_config(database_path: Path) -> Config:
    """Alembic configuration without an ini file (the app runs migrations itself)."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR).replace("%", "%%"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path}".replace("%", "%%"))
    return config


class Database:
    """The app database: one SQLite file in the data directory."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
        event.listen(self.engine.sync_engine, "connect", _configure_connection)
        self.sessions = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)

    def migrate(self) -> None:
        """Upgrade to the latest schema. Synchronous: run it in a worker thread from async code."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")  # persistent: stored in the file
        command.upgrade(alembic_config(self.path), "head")

    async def dispose(self) -> None:
        """Close pooled connections."""
        await self.engine.dispose()
