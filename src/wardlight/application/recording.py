"""Recording games and managing recordings (ADR 0007, docs/ARCHITECTURE.md §12).

While recording is on, the game adapters send every answer to `GameRecorder` (it is their sample
sink). A file is opened when the lifecycle leaves idle and closed when it returns to idle, so one
file holds one game from champion select to the end of post-game. The Live Client's answers are
written every poll; the League client's only when they change. The latest answer of each source is
kept, so a new file starts with the state the game was in. Recording pauses during a replay.
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from wardlight.application.events import PhaseChanged
from wardlight.application.ports.recording import RecordingFile, RecordingFiles
from wardlight.application.ports.storage import (
    RecordingInfo,
    RecordingRepository,
    SettingsRepository,
)
from wardlight.domain.errors import NotFoundError
from wardlight.domain.lifecycle import GamePhase
from wardlight.domain.recording import RecordingHeader, Sample, SampleSource

RECORD_GAMES_SETTING = "developer.record_games"
_CHANGES_ONLY = frozenset({SampleSource.LCU})


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class RecorderStatus:
    """Whether games are recorded, and the file being written."""

    enabled: bool
    forced: bool
    """Turned on by `WARDLIGHT_RECORD_GAMES` (the UI cannot turn it off)."""
    file_name: str | None
    since: datetime | None


@dataclass(slots=True)
class _Open:
    file: RecordingFile
    started: float
    created_at: datetime
    written: dict[tuple[SampleSource, str], tuple[object | None, str | None]]


class GameRecorder:
    """The sample sink of the game adapters, and the recordings it writes."""

    def __init__(
        self,
        files: RecordingFiles,
        recordings: RecordingRepository,
        settings: SettingsRepository,
        *,
        app_version: str,
        poll_interval_s: float,
        forced: bool = False,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._files = files
        self._recordings = recordings
        self._settings = settings
        self._app_version = app_version
        self._interval = poll_interval_s
        self._forced = forced
        self._enabled = forced
        self._suspended = False
        self._clock = clock
        self._now = now
        self._latest: dict[tuple[SampleSource, str], tuple[object | None, str | None]] = {}
        self._open: _Open | None = None

    @property
    def active(self) -> bool:
        """Whether the adapters should send samples."""
        return self._enabled and not self._suspended

    def status(self) -> RecorderStatus:
        """For the UI."""
        current = self._open
        return RecorderStatus(
            enabled=self._enabled,
            forced=self._forced,
            file_name=None if current is None else current.file.file_name,
            since=None if current is None else current.created_at,
        )

    async def load(self) -> None:
        """Read the stored on/off choice."""
        self._enabled = self._forced or await self._settings.get(RECORD_GAMES_SETTING) is True

    async def set_enabled(self, *, enabled: bool) -> RecorderStatus:
        """Turn recording on or off (off closes the current file)."""
        await self._settings.set(RECORD_GAMES_SETTING, enabled)
        self._enabled = self._forced or enabled
        if not self._enabled:
            await self.close()
        return self.status()

    async def pause(self) -> None:
        """Stop recording while a replay runs (the file being written is closed first)."""
        await self.close()
        self._suspended = True

    def resume(self) -> None:
        """Record again after a replay."""
        self._suspended = False

    def record(
        self, source: SampleSource, endpoint: str, data: object | None, error: str | None = None
    ) -> None:
        """One answer of a source (called by the adapters while `active`)."""
        if not self.active:
            return
        key, answer = (source, endpoint), (data, error)
        self._latest[key] = answer
        current = self._open
        if current is None or (source in _CHANGES_ONLY and current.written.get(key) == answer):
            return
        current.written[key] = answer
        current.file.write(Sample(self._clock() - current.started, source, endpoint, data, error))

    async def on_phase(self, event: PhaseChanged) -> None:
        """Open a file when a game cycle starts, close it when the cycle ends."""
        if not self.active:
            return
        if event.current is GamePhase.IDLE:
            await self.close()
        elif self._open is None:
            await self._start()

    async def close(self) -> None:
        """Finish the current file, if any, and index it."""
        current, self._open = self._open, None
        if current is None:
            return
        duration = self._clock() - current.started
        size = await asyncio.to_thread(current.file.close, duration)
        info = RecordingInfo(
            current.file.file_name, current.created_at, duration, size, anonymized=False
        )
        await self._recordings.add(info)

    async def _start(self) -> None:
        created_at = self._now()
        header = RecordingHeader(created_at, self._app_version, self._interval)
        file = await asyncio.to_thread(self._files.create, header)
        current = _Open(file, self._clock(), created_at, dict(self._latest))
        for (source, endpoint), (data, error) in self._latest.items():
            file.write(Sample(0.0, source, endpoint, data, error))
        self._open = current


class Recordings:
    """The recordings the player has: list, anonymize, delete."""

    def __init__(self, files: RecordingFiles, recordings: RecordingRepository) -> None:
        self._files = files
        self._recordings = recordings

    async def list(self) -> list[RecordingInfo]:
        """Newest first."""
        return await self._recordings.list()

    async def get(self, file_name: str) -> RecordingInfo:
        """One indexed recording (`NotFoundError` otherwise)."""
        for recording in await self._recordings.list():
            if recording.file_name == file_name:
                return recording
        raise NotFoundError(f"no recording named {file_name}")

    async def anonymize(self, file_name: str) -> RecordingInfo:
        """An anonymized copy, indexed next to the original."""
        original = await self.get(file_name)
        name, size = await asyncio.to_thread(self._files.anonymize, file_name)
        copy = RecordingInfo(name, original.created_at, original.duration_s, size, anonymized=True)
        await self._recordings.remove(name)  # anonymizing again replaces the earlier copy
        return await self._recordings.add(copy)

    async def delete(self, file_name: str) -> None:
        """Remove the file and its index entry."""
        await self.get(file_name)
        await asyncio.to_thread(self._files.delete, file_name)
        await self._recordings.remove(file_name)
