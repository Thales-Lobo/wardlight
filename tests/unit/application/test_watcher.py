import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest

from wardlight.application.bus import EventBus
from wardlight.application.events import (
    ChampSelectUpdated,
    Event,
    GameEnded,
    GameStarted,
    PhaseChanged,
)
from wardlight.application.watcher import GameWatcher
from wardlight.domain.champ_select import Ally, ChampSelect, Position, SelectStage
from wardlight.domain.errors import SourceUnavailableError
from wardlight.domain.lifecycle import POST_GAME_TIMEOUT_S, GamePhase

AT = datetime(2026, 12, 5, tzinfo=UTC)


class Script:
    """Sources that replay (client phase, game time) pairs, one per poll."""

    def __init__(self, steps: list[tuple[str | None, float | None]]) -> None:
        self._steps: Iterator[tuple[str | None, float | None]] = iter(steps)
        self._current: tuple[str | None, float | None] = (None, None)
        self.session: ChampSelect | None = None

    async def gameflow_phase(self) -> str | None:
        self._current = next(self._steps)
        return self._current[0]

    async def champ_select(self) -> ChampSelect | None:
        return self.session

    async def game_time(self) -> float | None:
        return self._current[1]


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def capturing_bus() -> tuple[EventBus, list[Event]]:
    bus = EventBus()
    events: list[Event] = []
    original = bus.publish

    def capture(event: Event) -> None:
        events.append(event)
        original(event)

    bus.publish = capture  # type: ignore[method-assign]
    return bus, events


def make(steps: list[tuple[str | None, float | None]]) -> tuple[GameWatcher, list[Event], Clock]:
    bus, events = capturing_bus()
    script = Script(steps)
    clock = Clock()
    watcher = GameWatcher(script, script, bus, clock=clock, now=lambda: AT)
    return watcher, events, clock


async def test_a_full_game_publishes_phase_changes_and_one_start_and_end() -> None:
    steps: list[tuple[str | None, float | None]] = [
        ("Lobby", None),
        ("ChampSelect", None),
        ("GameStart", None),
        ("InProgress", 0.0),
        ("InProgress", 30.0),
        ("InProgress", None),  # brief reconnect
        ("InProgress", 95.0),
        ("WaitingForStats", None),
        ("EndOfGame", None),
        ("Lobby", None),
    ]
    watcher, events, _ = make(steps)
    phases = [await watcher.poll_once() for _ in steps]
    assert phases[-1] is GamePhase.IDLE
    changes = [(e.previous, e.current) for e in events if isinstance(e, PhaseChanged)]
    assert changes == [
        (GamePhase.IDLE, GamePhase.CHAMP_SELECT),
        (GamePhase.CHAMP_SELECT, GamePhase.LOADING),
        (GamePhase.LOADING, GamePhase.IN_GAME),
        (GamePhase.IN_GAME, GamePhase.LOADING),
        (GamePhase.LOADING, GamePhase.IN_GAME),
        (GamePhase.IN_GAME, GamePhase.POST_GAME),
        (GamePhase.POST_GAME, GamePhase.IDLE),
    ]
    assert sum(isinstance(e, GameStarted) for e in events) == 1
    ended = [e for e in events if isinstance(e, GameEnded)]
    assert ended == [GameEnded(at=AT, game_time_s=95.0)]


async def test_post_game_times_out_without_the_client() -> None:
    watcher, _, clock = make([(None, 60.0), (None, None), (None, None), (None, None)])
    assert await watcher.poll_once() is GamePhase.IN_GAME
    assert await watcher.poll_once() is GamePhase.POST_GAME
    clock.now += POST_GAME_TIMEOUT_S - 1
    assert await watcher.poll_once() is GamePhase.POST_GAME
    clock.now += 1
    assert await watcher.poll_once() is GamePhase.IDLE


def session(champion_id: int | None) -> ChampSelect:
    me = Ally(0, champion_id, None, Position.MIDDLE, None)
    return ChampSelect(1, SelectStage.BAN_PICK, 0, allies=(me,), enemies=(), bans=())


async def test_champion_select_changes_are_published_once_each() -> None:
    steps: list[tuple[str | None, float | None]] = [("ChampSelect", None)] * 4
    script = Script([*steps, ("Lobby", None), ("ChampSelect", None)])
    bus, events = capturing_bus()
    watcher = GameWatcher(script, script, bus, now=lambda: AT)
    await watcher.poll_once()  # no session yet (the client answers 404 for a moment)
    script.session = session(None)
    await watcher.poll_once()
    await watcher.poll_once()  # unchanged: nothing published
    script.session = session(103)
    await watcher.poll_once()
    await watcher.poll_once()  # back to the lobby
    await watcher.poll_once()  # a new champion select publishes again
    updates = [e for e in events if isinstance(e, ChampSelectUpdated)]
    assert [u.session.allies[0].champion_id for u in updates] == [None, 103, 103]
    assert all(u.at == AT for u in updates)


class Failing:
    calls = 0

    async def gameflow_phase(self) -> str | None:
        self.calls += 1
        raise SourceUnavailableError("lcu", "not running")

    async def champ_select(self) -> ChampSelect | None:
        return None

    async def game_time(self) -> float | None:
        return None


async def test_run_keeps_polling_after_source_errors(caplog: pytest.LogCaptureFixture) -> None:
    source = Failing()
    watcher = GameWatcher(source, source, EventBus(), interval_s=0)
    task = asyncio.create_task(watcher.run())
    for _ in range(10):
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert source.calls >= 2
    assert "game sources unavailable" in caplog.text
    assert watcher.phase is GamePhase.IDLE
