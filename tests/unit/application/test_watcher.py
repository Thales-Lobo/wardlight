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
    LiveTick,
    PhaseChanged,
)
from wardlight.application.watcher import LIVE_GRACE_POLLS, GameWatcher
from wardlight.domain.champ_select import Ally, ChampSelect, Position, SelectStage
from wardlight.domain.errors import SourceUnavailableError
from wardlight.domain.lifecycle import POST_GAME_TIMEOUT_S, GamePhase
from wardlight.domain.live_game import GAME_END, GameEvent, LiveSnapshot

AT = datetime(2026, 12, 5, tzinfo=UTC)
END = -1.0
"""A game time that stands for "the game announced its end" in the scripts below."""

type Step = tuple[str | None, float | None]


def snapshot(game_time: float) -> LiveSnapshot:
    ended = game_time == END
    events = (GameEvent(0, GAME_END, 1500.0, detail="Win"),) if ended else ()
    return LiveSnapshot(1500.0 if ended else game_time, "CLASSIC", 11, None, (), events)


class Script:
    """Sources that replay (client phase, game time) pairs, one per poll."""

    def __init__(self, steps: list[Step]) -> None:
        self._steps: Iterator[Step] = iter(steps)
        self._current: Step = (None, None)
        self.session: ChampSelect | None = None

    async def gameflow_phase(self) -> str | None:
        self._current = next(self._steps)
        return self._current[0]

    async def champ_select(self) -> ChampSelect | None:
        return self.session

    async def snapshot(self) -> LiveSnapshot | None:
        game_time = self._current[1]
        return None if game_time is None else snapshot(game_time)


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


def make(steps: list[Step]) -> tuple[GameWatcher, list[Event], Clock]:
    bus, events = capturing_bus()
    script = Script(steps)
    clock = Clock()
    watcher = GameWatcher(script, script, bus, clock=clock, now=lambda: AT)
    return watcher, events, clock


def changes(events: list[Event]) -> list[tuple[GamePhase, GamePhase]]:
    return [(e.previous, e.current) for e in events if isinstance(e, PhaseChanged)]


async def test_a_full_game_publishes_phase_changes_and_one_start_and_end() -> None:
    steps: list[Step] = [
        ("Lobby", None),
        ("ChampSelect", None),
        ("GameStart", None),
        ("InProgress", 0.0),  # loading screen
        ("InProgress", 30.0),
        ("InProgress", None),  # a stalled poll: still the same game
        ("InProgress", 95.0),
        ("InProgress", END),  # the nexus fell; the end screen shows
        ("InProgress", END),
        ("WaitingForStats", None),
        ("EndOfGame", None),
        ("Lobby", None),
    ]
    watcher, events, _ = make(steps)
    phases = [await watcher.poll_once() for _ in steps]
    assert phases[-1] is GamePhase.IDLE
    assert changes(events) == [
        (GamePhase.IDLE, GamePhase.CHAMP_SELECT),
        (GamePhase.CHAMP_SELECT, GamePhase.LOADING),
        (GamePhase.LOADING, GamePhase.IN_GAME),
        (GamePhase.IN_GAME, GamePhase.POST_GAME),
        (GamePhase.POST_GAME, GamePhase.IDLE),
    ]
    assert sum(isinstance(e, GameStarted) for e in events) == 1
    ended = [e for e in events if isinstance(e, GameEnded)]
    assert ended == [GameEnded(at=AT, game_time_s=95.0)]


async def test_ticks_are_published_for_each_fresh_snapshot_in_game() -> None:
    steps: list[Step] = [
        ("InProgress", 0.0),
        ("InProgress", 30.0),
        ("InProgress", None),
        ("InProgress", 31.5),
        ("InProgress", END),
    ]
    watcher, events, _ = make(steps)
    for _ in steps:
        await watcher.poll_once()
    ticks = [e.snapshot.game_time_s for e in events if isinstance(e, LiveTick)]
    assert ticks == [30.0, 31.5]


async def test_a_game_that_stops_answering_ends_after_the_grace_polls() -> None:
    steps: list[Step] = [(None, 60.0), *[(None, None)] * (LIVE_GRACE_POLLS + 1)]
    watcher, events, _ = make(steps)
    phases = [await watcher.poll_once() for _ in steps]
    assert phases == [GamePhase.IN_GAME] * (LIVE_GRACE_POLLS + 1) + [GamePhase.POST_GAME]
    assert [e for e in events if isinstance(e, GameEnded)] == [GameEnded(AT, game_time_s=60.0)]


async def test_a_long_reconnect_goes_back_to_loading_without_a_new_game() -> None:
    steps: list[Step] = [
        ("InProgress", 60.0),
        *[("Reconnect", None)] * (LIVE_GRACE_POLLS + 1),
        ("InProgress", 75.0),
    ]
    watcher, events, _ = make(steps)
    for _ in steps:
        await watcher.poll_once()
    assert changes(events) == [
        (GamePhase.IDLE, GamePhase.IN_GAME),
        (GamePhase.IN_GAME, GamePhase.LOADING),
        (GamePhase.LOADING, GamePhase.IN_GAME),
    ]
    assert sum(isinstance(e, GameStarted) for e in events) == 1
    assert not [e for e in events if isinstance(e, GameEnded)]


async def test_post_game_times_out_without_the_client() -> None:
    watcher, _, clock = make([(None, 60.0), (None, END), (None, None), (None, None)])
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
    steps: list[Step] = [("ChampSelect", None)] * 4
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


class Flaky:
    """An LCU that fails for a few polls, then answers; no game runs."""

    def __init__(self, failures: int, error: Exception) -> None:
        self.calls = 0
        self.failures = failures
        self.error = error

    async def gameflow_phase(self) -> str | None:
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error
        return "Lobby"

    async def champ_select(self) -> ChampSelect | None:
        return None

    async def snapshot(self) -> LiveSnapshot | None:
        return None


async def test_a_failing_source_is_logged_once_per_outage(caplog: pytest.LogCaptureFixture) -> None:
    source = Flaky(3, SourceUnavailableError("LCU", "no answer in time"))
    watcher = GameWatcher(source, source, EventBus())
    caplog.set_level("INFO")
    for _ in range(5):
        assert await watcher.poll_once() is GamePhase.IDLE
    assert caplog.text.count("game source failing: LCU unavailable: no answer in time") == 1
    assert caplog.text.count("game source answers again: LCU") == 1


async def test_run_keeps_polling_after_unexpected_errors(caplog: pytest.LogCaptureFixture) -> None:
    source = Flaky(2, RuntimeError("bug"))
    watcher = GameWatcher(source, source, EventBus(), interval_s=0)
    task = asyncio.create_task(watcher.run())
    for _ in range(10):
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert source.calls >= 3
    assert caplog.text.count("game watcher poll failed") == 2
    assert watcher.phase is GamePhase.IDLE


class Counting(Script):
    def __init__(self, steps: list[Step]) -> None:
        super().__init__(steps)
        self.live_calls = 0

    async def snapshot(self) -> LiveSnapshot | None:
        self.live_calls += 1
        return await super().snapshot()


async def test_the_game_is_not_asked_while_the_client_rules_one_out() -> None:
    script = Counting([("Lobby", None), ("ChampSelect", None), ("InProgress", 30.0), (None, None)])
    watcher = GameWatcher(script, script, EventBus(), now=lambda: AT)
    for _ in range(4):
        await watcher.poll_once()
    assert script.live_calls == 2


async def test_back_in_the_lobby_ends_the_game_without_grace() -> None:
    watcher, events, _ = make([("InProgress", 60.0), ("Lobby", None)])
    assert await watcher.poll_once() is GamePhase.IN_GAME
    assert await watcher.poll_once() is GamePhase.IDLE
    assert [e for e in events if isinstance(e, GameEnded)] == [GameEnded(AT, game_time_s=60.0)]


async def test_polls_errors_and_latency_are_counted_per_source() -> None:
    ticks = iter([0.0, 0.004, 1.0, 1.002, 2.0, 2.010, 3.0, 3.001])
    source = Flaky(1, SourceUnavailableError("LCU", "no answer in time"))
    watcher = GameWatcher(source, source, EventBus(), timer=lambda: next(ticks))
    await watcher.poll_once()  # LCU fails; the Live Client is asked (no client: a game may run)
    await watcher.poll_once()  # LCU says Lobby: the Live Client is not asked
    stats = {s.source: s for s in watcher.source_stats()}
    lcu, live = stats["LCU"], stats["Live Client"]
    assert (lcu.polls, lcu.errors, lcu.error_rate) == (2, 1, 0.5)
    assert lcu.last_latency_ms == pytest.approx(10.0)
    assert lcu.average_latency_ms == pytest.approx(4.0 + 0.2 * (10.0 - 4.0))
    assert (live.polls, live.errors) == (1, 0)
    assert live.last_latency_ms == pytest.approx(2.0)
    assert lcu.last_error is None  # the second poll answered
    assert watcher.client_phase == "Lobby"
