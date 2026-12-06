"""Game watcher: polls the sources, applies the lifecycle and publishes events on change."""

import asyncio
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime

from wardlight.application.bus import EventBus
from wardlight.application.events import ChampSelectUpdated, GameEnded, GameStarted, PhaseChanged
from wardlight.application.ports.game import LeagueClientSource, LiveGameSource
from wardlight.domain.champ_select import ChampSelect
from wardlight.domain.errors import WardlightError
from wardlight.domain.lifecycle import GamePhase, Observation, next_phase

POLL_INTERVAL_S = 1.0
_log = logging.getLogger(__name__)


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
    ) -> None:
        self._client = client
        self._live = live
        self._bus = bus
        self._clock = clock
        self._now = now
        self._interval_s = interval_s
        self._phase = GamePhase.IDLE
        self._since = clock()
        self._in_match = False
        self._last_game_time: float | None = None
        self._last_select: ChampSelect | None = None

    @property
    def phase(self) -> GamePhase:
        """The last computed phase."""
        return self._phase

    async def poll_once(self) -> GamePhase:
        """Observe the sources once, publish what changed, return the phase."""
        observation = Observation(await self._client.gameflow_phase(), await self._live.game_time())
        if observation.game_running:
            self._last_game_time = observation.game_time_s
        new = next_phase(self._phase, observation, self._clock() - self._since)
        if new is not self._phase:
            self._transition(new)
        if self._phase is GamePhase.CHAMP_SELECT:
            await self._poll_champ_select()
        else:
            self._last_select = None
        return self._phase

    async def run(self) -> None:
        """Poll until cancelled. Source failures are logged and retried at the next poll."""
        while True:
            try:
                await self.poll_once()
            except WardlightError as exc:
                _log.warning("game sources unavailable: %s", exc)
            await asyncio.sleep(self._interval_s)

    async def _poll_champ_select(self) -> None:
        session = await self._client.champ_select()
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
