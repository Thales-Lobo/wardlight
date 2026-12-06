"""Game watcher: polls the sources, applies the lifecycle and publishes events on change.

A source that fails (unreachable, invalid payload) counts as "not answering" for that poll; the
failure is logged when it starts and when the source recovers, never once per poll. While in game,
a few missed Live Client polls in a row are tolerated (the game stalls for a moment on reconnects
and heavy fights), so one slow answer never ends a match.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from wardlight.application.bus import EventBus
from wardlight.application.events import (
    ChampSelectUpdated,
    GameEnded,
    GameStarted,
    LiveTick,
    PhaseChanged,
)
from wardlight.application.ports.game import LeagueClientSource, LiveGameSource
from wardlight.domain.champ_select import ChampSelect
from wardlight.domain.doctor import SourceStats
from wardlight.domain.errors import WardlightError
from wardlight.domain.lifecycle import GamePhase, Observation, live_game_possible, next_phase
from wardlight.domain.live_game import LiveSnapshot

POLL_INTERVAL_S = 1.0
LIVE_GRACE_POLLS = 3
"""Missed Live Client polls in a row that still count as the same running game."""
LATENCY_SMOOTHING = 0.2
"""Weight of the newest poll in the average latency (an exponential moving average)."""
_log = logging.getLogger(__name__)


@dataclass(slots=True)
class _Counts:
    polls: int = 0
    errors: int = 0
    last_ms: float | None = None
    average_ms: float | None = None
    last_error: str | None = None

    def add(self, latency_ms: float, *, error: str | None = None) -> None:
        self.polls += 1
        self.errors += error is not None
        self.last_error = error
        self.last_ms = latency_ms
        previous = self.average_ms
        self.average_ms = (
            latency_ms
            if previous is None
            else previous + LATENCY_SMOOTHING * (latency_ms - previous)
        )


def _utc_now() -> datetime:
    return datetime.now(UTC)


class GameWatcher:
    """Current lifecycle phase, kept up to date by polling."""

    def __init__(
        self,
        client: LeagueClientSource,
        live: LiveGameSource,
        bus: EventBus,
        *,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = _utc_now,
        interval_s: float = POLL_INTERVAL_S,
        timer: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._client = client
        self._live = live
        self._bus = bus
        self._clock = clock
        self._now = now
        self.interval_s = interval_s
        """Seconds between polls (a replay changes it to follow its speed)."""
        self._phase = GamePhase.IDLE
        self._since = clock()
        self._in_match = False
        self._last_game_time: float | None = None
        self._last_snapshot: LiveSnapshot | None = None
        self._live_misses = 0
        self._last_select: ChampSelect | None = None
        self._failing: set[str] = set()
        self._client_phase: str | None = None
        self._timer = timer
        self._counts: dict[str, _Counts] = {}

    @property
    def phase(self) -> GamePhase:
        """The last computed phase."""
        return self._phase

    @property
    def client_phase(self) -> str | None:
        """The League client's phase at the last poll (None when it did not answer)."""
        return self._client_phase

    def source_stats(self) -> list[SourceStats]:
        """Polls, errors and latency per source since the app started (runtime metrics)."""
        return [
            SourceStats(source, c.polls, c.errors, c.last_ms, c.average_ms, c.last_error)
            for source, c in self._counts.items()
        ]

    async def poll_once(self) -> GamePhase:
        """Observe the sources once, publish what changed, return the phase."""
        client_phase = await self._read("LCU", self._client.gameflow_phase)
        self._client_phase = client_phase
        fresh, snapshot = await self._read_live(client_phase)
        observation = Observation(
            client_phase,
            None if snapshot is None else snapshot.game_time_s,
            game_ended=snapshot is not None and snapshot.game_ended,
        )
        if observation.game_running:
            self._last_game_time = observation.game_time_s
        new = next_phase(self._phase, observation, self._clock() - self._since)
        if new is not self._phase:
            self._transition(new)
        if self._phase is GamePhase.IN_GAME and fresh is not None:
            self._bus.publish(LiveTick(snapshot=fresh, at=self._now()))
        if self._phase is GamePhase.CHAMP_SELECT:
            await self._poll_champ_select()
        else:
            self._last_select = None
        return self._phase

    async def run(self) -> None:
        """Poll until cancelled. Nothing a poll raises stops the watcher."""
        while True:
            try:
                await self.poll_once()
            except Exception:  # noqa: BLE001 - a background task logs and continues (§8)
                _log.exception("game watcher poll failed")
            await asyncio.sleep(self.interval_s)

    async def _read[T](self, source: str, read: Callable[[], Awaitable[T | None]]) -> T | None:
        """Read one source; a failure reads as "not answering" and is logged once per outage."""
        counts = self._counts.setdefault(source, _Counts())
        started = self._timer()
        try:
            value = await read()
        except WardlightError as exc:
            counts.add((self._timer() - started) * 1000, error=str(exc))
            if source not in self._failing:
                self._failing.add(source)
                _log.warning("game source failing: %s", exc)
            return None
        counts.add((self._timer() - started) * 1000)
        if source in self._failing:
            self._failing.discard(source)
            _log.info("game source answers again: %s", source)
        return value

    async def _read_live(
        self, client_phase: str | None
    ) -> tuple[LiveSnapshot | None, LiveSnapshot | None]:
        """The fresh snapshot (or None), and the snapshot to observe.

        While in game, a missed poll is observed as the last snapshot, up to the grace polls. The
        game is not asked at all while the client says none can be running.
        """
        if not live_game_possible(client_phase):
            self._live_misses = 0
            self._last_snapshot = None
            return None, None
        fresh = await self._read("Live Client", self._live.snapshot)
        if fresh is not None:
            self._live_misses = 0
            self._last_snapshot = fresh
            return fresh, fresh
        self._live_misses += 1
        if self._phase is GamePhase.IN_GAME and self._live_misses <= LIVE_GRACE_POLLS:
            return None, self._last_snapshot
        self._last_snapshot = None
        return None, None

    async def _poll_champ_select(self) -> None:
        session = await self._read("LCU champion select", self._client.champ_select)
        if session is not None and session != self._last_select:
            self._last_select = session
            self._bus.publish(ChampSelectUpdated(session=session, at=self._now()))

    def _transition(self, new: GamePhase) -> None:
        at = self._now()
        self._bus.publish(PhaseChanged(previous=self._phase, current=new, at=at))
        if new is GamePhase.IN_GAME and not self._in_match:
            self._in_match = True
            self._bus.publish(GameStarted(at=at))
        elif new in {GamePhase.POST_GAME, GamePhase.IDLE} and self._in_match:
            self._in_match = False
            self._bus.publish(GameEnded(at=at, game_time_s=self._last_game_time))
            self._last_game_time = None
        self._phase = new
        self._since = self._clock()
