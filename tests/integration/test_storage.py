from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlmodel import SQLModel

from wardlight.adapters.outbound.storage import tables  # noqa: F401 - registers the tables
from wardlight.adapters.outbound.storage.database import Database
from wardlight.adapters.outbound.storage.raw_store import GzipJsonRawStore, UnsafePathError
from wardlight.adapters.outbound.storage.repositories import (
    SqlAccountRepository,
    SqlRecordingRepository,
    SqlSettingsRepository,
)
from wardlight.application.ports.storage import RecordingInfo
from wardlight.domain.accounts import Account
from wardlight.domain.errors import ConflictError, NotFoundError
from wardlight.domain.riot import Platform, RiotId

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


@pytest.fixture
async def database(tmp_path: Path):
    db = Database(tmp_path / "data" / "wardlight.sqlite3")
    db.migrate()
    yield db
    await db.dispose()


def account(name: str = "Player One", tag: str = "EUW", platform: Platform = Platform.EUW1):
    return Account(riot_id=RiotId(name, tag), platform=platform, created_at=NOW)


def test_migrations_match_the_models(tmp_path: Path) -> None:
    db = Database(tmp_path / "wardlight.sqlite3")
    db.migrate()
    engine = sa.create_engine(f"sqlite:///{db.path}")
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), SQLModel.metadata)
        pragmas = {
            name: connection.exec_driver_sql(f"PRAGMA {name}").scalar()
            for name in ("journal_mode",)
        }
    engine.dispose()
    assert diff == []
    assert pragmas["journal_mode"] == "wal"


def test_migrate_is_idempotent(tmp_path: Path) -> None:
    db = Database(tmp_path / "wardlight.sqlite3")
    db.migrate()
    db.migrate()
    assert db.path.is_file()


async def test_accounts_lifecycle(database: Database) -> None:
    repo = SqlAccountRepository(database.sessions)
    first = await repo.add(account())
    second = await repo.add(account("Player Two", "BR1", Platform.BR1))
    assert first.id is not None
    assert second.id is not None
    assert [a.riot_id for a in await repo.list()] == [first.riot_id, second.riot_id]
    assert await repo.active() is None

    await repo.activate(second.id)
    active = await repo.active()
    assert active is not None
    assert active.id == second.id
    await repo.activate(first.id)
    assert [a.active for a in await repo.list()] == [True, False]

    await repo.set_puuid(first.id, "puuid-1")
    stored = await repo.get(first.id)
    assert stored is not None
    assert stored.puuid == "puuid-1"
    assert stored.created_at == NOW

    await repo.remove(second.id)
    assert await repo.get(second.id) is None
    with pytest.raises(NotFoundError):
        await repo.activate(second.id)
    with pytest.raises(NotFoundError):
        await repo.set_puuid(second.id, "x")


async def test_duplicate_account_is_a_conflict(database: Database) -> None:
    repo = SqlAccountRepository(database.sessions)
    await repo.add(account())
    with pytest.raises(ConflictError, match="already exists"):
        await repo.add(account())
    await repo.add(account(platform=Platform.NA1))  # same Riot ID on another platform is fine


async def test_settings_store_json_values(database: Database) -> None:
    repo = SqlSettingsRepository(database.sessions)
    assert await repo.get("session.limits") is None
    await repo.set("session.limits", {"games_per_day": 4, "stop_after_losses": 2})
    await repo.set("ui.compact", value=True)
    await repo.set("ui.compact", value=False)
    assert await repo.get("session.limits") == {"games_per_day": 4, "stop_after_losses": 2}
    assert await repo.all() == {
        "session.limits": {"games_per_day": 4, "stop_after_losses": 2},
        "ui.compact": False,
    }


async def test_recordings_index(database: Database) -> None:
    repo = SqlRecordingRepository(database.sessions)
    older = RecordingInfo("a.jsonl.gz", NOW - timedelta(days=1), 1800.0, 2048, anonymized=True)
    newer = RecordingInfo("b.jsonl.gz", NOW, 1500.5, 1024, anonymized=False, game_version="16.23.1")
    await repo.add(older)
    stored = await repo.add(newer)
    assert stored.id is not None
    assert [r.file_name for r in await repo.list()] == ["b.jsonl.gz", "a.jsonl.gz"]
    with pytest.raises(ConflictError):
        await repo.add(newer)
    await repo.remove("a.jsonl.gz")
    assert [r.file_name for r in await repo.list()] == ["b.jsonl.gz"]


def test_raw_store_round_trip_and_path_safety(tmp_path: Path) -> None:
    store = GzipJsonRawStore(tmp_path)
    path = store.save("EUW1_123", "timeline", {"frames": [1, 2, 3], "name": "Ü"})
    assert path == "raw/EUW1_123/timeline.json.gz"
    assert store.load(path) == {"frames": [1, 2, 3], "name": "Ü"}
    with pytest.raises(UnsafePathError):
        store.save("../escape", "match", {})
    with pytest.raises(UnsafePathError):
        store.load("../outside.json.gz")
    with pytest.raises(NotFoundError):
        store.load("raw/EUW1_999/match.json.gz")
