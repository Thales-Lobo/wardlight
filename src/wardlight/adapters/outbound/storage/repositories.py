"""SQLite implementations of the persistence ports (wardlight.application.ports.storage)."""

from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from wardlight.adapters.outbound.storage.tables import AccountRow, RecordingRow, SettingRow
from wardlight.application.ports.storage import JsonValue, RecordingInfo
from wardlight.domain.accounts import Account
from wardlight.domain.errors import ConflictError, NotFoundError
from wardlight.domain.riot import Platform, RiotId

type Sessions = async_sessionmaker[AsyncSession]


def _aware(moment: datetime) -> datetime:
    """SQLite drops the time zone; every stored time is UTC."""
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _to_account(row: AccountRow) -> Account:
    return Account(
        id=row.id,
        riot_id=RiotId(row.game_name, row.tag_line),
        platform=Platform(row.platform),
        puuid=row.puuid,
        active=row.active,
        created_at=_aware(row.created_at),
    )


class SqlAccountRepository:
    """`accounts` table."""

    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def add(self, account: Account) -> Account:
        """Store a new account; a duplicate Riot ID on the same platform is a conflict."""
        row = AccountRow(
            game_name=account.riot_id.game_name,
            tag_line=account.riot_id.tag_line,
            platform=account.platform.value,
            puuid=account.puuid,
            active=account.active,
            created_at=account.created_at,
        )
        async with self._sessions() as session:
            session.add(row)
            try:
                await session.commit()
            except IntegrityError as exc:
                raise ConflictError(
                    f"{account.riot_id} on {account.platform} already exists"
                ) from exc
            await session.refresh(row)
        return _to_account(row)

    async def list(self) -> list[Account]:
        """All accounts, oldest first."""
        async with self._sessions() as session:
            rows = await session.exec(select(AccountRow).order_by(col(AccountRow.id)))
            return [_to_account(row) for row in rows]

    async def get(self, account_id: int) -> Account | None:
        """One account by id."""
        async with self._sessions() as session:
            row = await session.get(AccountRow, account_id)
            return None if row is None else _to_account(row)

    async def active(self) -> Account | None:
        """The active account, if any."""
        async with self._sessions() as session:
            rows = await session.exec(select(AccountRow).where(col(AccountRow.active)))
            row = rows.first()
            return None if row is None else _to_account(row)

    async def activate(self, account_id: int) -> None:
        """Make one account active and the others inactive, atomically."""
        async with self._sessions() as session, session.begin():
            if await session.get(AccountRow, account_id) is None:
                raise NotFoundError(f"account {account_id} does not exist")
            await session.exec(update(AccountRow).values(active=False))
            await session.exec(
                update(AccountRow).where(col(AccountRow.id) == account_id).values(active=True)
            )

    async def set_puuid(self, account_id: int, puuid: str) -> None:
        """Record the PUUID resolved through account-v1."""
        async with self._sessions() as session, session.begin():
            row = await session.get(AccountRow, account_id)
            if row is None:
                raise NotFoundError(f"account {account_id} does not exist")
            row.puuid = puuid

    async def remove(self, account_id: int) -> None:
        """Delete an account (no error when it does not exist)."""
        async with self._sessions() as session, session.begin():
            await session.exec(delete(AccountRow).where(col(AccountRow.id) == account_id))


class SqlSettingsRepository:
    """`settings` table."""

    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def get(self, key: str) -> JsonValue:
        """Value for `key`, or None when unset."""
        async with self._sessions() as session:
            row = await session.get(SettingRow, key)
            return None if row is None else row.value

    async def set(self, key: str, value: JsonValue) -> None:
        """Create or replace a setting."""
        async with self._sessions() as session, session.begin():
            row = await session.get(SettingRow, key)
            now = datetime.now(UTC)
            if row is None:
                session.add(SettingRow(key=key, value=value, updated_at=now))
            else:
                row.value = value
                row.updated_at = now

    async def all(self) -> dict[str, JsonValue]:
        """Every stored setting."""
        async with self._sessions() as session:
            rows = await session.exec(select(SettingRow))
            return {row.key: row.value for row in rows}


def _to_recording(row: RecordingRow) -> RecordingInfo:
    return RecordingInfo(
        id=row.id,
        file_name=row.file_name,
        created_at=_aware(row.created_at),
        duration_s=row.duration_s,
        size_bytes=row.size_bytes,
        anonymized=row.anonymized,
        game_version=row.game_version,
    )


class SqlRecordingRepository:
    """`recordings` table."""

    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def add(self, recording: RecordingInfo) -> RecordingInfo:
        """Index a recording file; the same file name twice is a conflict."""
        row = RecordingRow(
            file_name=recording.file_name,
            created_at=recording.created_at,
            duration_s=recording.duration_s,
            size_bytes=recording.size_bytes,
            anonymized=recording.anonymized,
            game_version=recording.game_version,
        )
        async with self._sessions() as session:
            session.add(row)
            try:
                await session.commit()
            except IntegrityError as exc:
                raise ConflictError(f"recording {recording.file_name} already indexed") from exc
            await session.refresh(row)
        return _to_recording(row)

    async def list(self) -> list[RecordingInfo]:
        """Newest first."""
        async with self._sessions() as session:
            statement = select(RecordingRow).order_by(col(RecordingRow.created_at).desc())
            return [_to_recording(row) for row in await session.exec(statement)]

    async def remove(self, file_name: str) -> None:
        """Forget a recording."""
        async with self._sessions() as session, session.begin():
            await session.exec(delete(RecordingRow).where(col(RecordingRow.file_name) == file_name))
