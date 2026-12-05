"""Persistence ports. Implemented by `wardlight.adapters.outbound.storage`."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from wardlight.domain.accounts import Account

type JsonValue = bool | int | float | str | Sequence[JsonValue] | Mapping[str, JsonValue] | None


class AccountRepository(Protocol):
    """Riot accounts registered by the player."""

    async def add(self, account: Account) -> Account:
        """Store a new account and return it with its id."""
        ...

    async def list(self) -> list[Account]:
        """All accounts, oldest first."""
        ...

    async def get(self, account_id: int) -> Account | None:
        """One account by id."""
        ...

    async def active(self) -> Account | None:
        """The active account, if any."""
        ...

    async def activate(self, account_id: int) -> None:
        """Make one account active and every other inactive."""
        ...

    async def set_puuid(self, account_id: int, puuid: str) -> None:
        """Record the PUUID resolved through account-v1."""
        ...

    async def remove(self, account_id: int) -> None:
        """Delete an account."""
        ...


class SettingsRepository(Protocol):
    """Non-secret user settings stored as JSON values."""

    async def get(self, key: str) -> JsonValue:
        """Value for `key`, or None when unset."""
        ...

    async def set(self, key: str, value: JsonValue) -> None:
        """Create or replace a setting."""
        ...

    async def all(self) -> dict[str, JsonValue]:
        """Every stored setting."""
        ...


@dataclass(frozen=True, slots=True)
class RecordingInfo:
    """A recorded game file in the data directory (format: docs/ARCHITECTURE.md §12)."""

    file_name: str
    created_at: datetime
    duration_s: float
    size_bytes: int
    anonymized: bool
    game_version: str | None = None
    id: int | None = None


class RecordingRepository(Protocol):
    """Index of recording files."""

    async def add(self, recording: RecordingInfo) -> RecordingInfo:
        """Store and return with id."""
        ...

    async def list(self) -> list[RecordingInfo]:
        """Newest first."""
        ...

    async def remove(self, file_name: str) -> None:
        """Forget a recording (the file is removed by the caller)."""
        ...


class RawResponseStore(Protocol):
    """Raw Riot API responses, kept compressed so metrics can be recomputed later."""

    def save(self, match_id: str, kind: str, payload: Mapping[str, JsonValue]) -> str:
        """Store a payload; returns a path relative to the data directory."""
        ...

    def load(self, relative_path: str) -> Mapping[str, JsonValue]:
        """Read a stored payload back."""
        ...
