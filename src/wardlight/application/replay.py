"""Replay: the watcher reads a recording instead of the game (ADR 0007).

`GameSources` is what the watcher polls: the real League client and game, or a replay when one is
running. Everything above it, the lifecycle, features and UI, works the same either way. During a
replay recording pauses, and the watcher polls faster at 10x and instant speeds.
"""

import asyncio
from dataclasses import dataclass
from pathlib import Path

from wardlight.application.ports.game import LeagueClientSource, LiveGameSource
from wardlight.application.ports.recording import RecordingFiles, Replay
from wardlight.application.recording import GameRecorder, Recordings
from wardlight.application.watcher import GameWatcher
from wardlight.domain.champ_select import ChampSelect
from wardlight.domain.live_game import LiveSnapshot
from wardlight.domain.recording import ReplaySpeed

INSTANT_POLL_S = 0.02
"""Seconds between polls at "instant" speed: one recorded sample per poll."""


class GameSources:
    """The game sources the watcher reads: the real ones, or a replay."""

    def __init__(self, client: LeagueClientSource, live: LiveGameSource) -> None:
        self._client = client
        self._live = live
        self.replay: Replay | None = None

    async def gameflow_phase(self) -> str | None:
        """From the replay if one runs, else from the League client."""
        return await (self.replay or self._client).gameflow_phase()

    async def champ_select(self) -> ChampSelect | None:
        """From the replay if one runs, else from the League client."""
        return await (self.replay or self._client).champ_select()

    async def snapshot(self) -> LiveSnapshot | None:
        """From the replay if one runs, else from the game."""
        return await (self.replay or self._live).snapshot()


@dataclass(frozen=True, slots=True)
class ReplayStatus:
    """The running replay, for the UI."""

    label: str
    speed: ReplaySpeed
    position_s: float
    duration_s: float
    finished: bool


class ReplayService:
    """Start and stop replays of recorded games."""

    def __init__(
        self,
        sources: GameSources,
        files: RecordingFiles,
        recordings: Recordings,
        recorder: GameRecorder,
        watcher: GameWatcher,
    ) -> None:
        self._sources = sources
        self._files = files
        self._recordings = recordings
        self._recorder = recorder
        self._watcher = watcher
        self._base_interval = watcher.interval_s
        self._running: tuple[str, ReplaySpeed] | None = None

    def status(self) -> ReplayStatus | None:
        """The running replay, if any."""
        replay = self._sources.replay
        if replay is None or self._running is None:
            return None
        label, speed = self._running
        return ReplayStatus(label, speed, replay.position_s, replay.duration_s, replay.finished)

    async def start(self, file_name: str, speed: ReplaySpeed) -> ReplayStatus:
        """Replay an indexed recording."""
        await self._recordings.get(file_name)
        return await self.start_file(self._files.path_of(file_name), speed)

    async def start_file(self, path: Path, speed: ReplaySpeed) -> ReplayStatus:
        """Replay a recording file (the CLI may name any file; the API only indexed ones)."""
        replay = await asyncio.to_thread(self._files.open_replay, path, speed)
        await self._recorder.pause()
        self._sources.replay = replay
        self._running = (path.name, speed)
        factor = speed.factor
        self._watcher.interval_s = (
            INSTANT_POLL_S if factor is None else self._base_interval / factor
        )
        return ReplayStatus(path.name, speed, replay.position_s, replay.duration_s, replay.finished)

    def stop(self) -> None:
        """Back to the real game sources."""
        self._sources.replay = None
        self._running = None
        self._watcher.interval_s = self._base_interval
        self._recorder.resume()
