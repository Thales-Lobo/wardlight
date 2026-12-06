import asyncio
from datetime import UTC, datetime

import pytest

from wardlight.application.bus import SNAPSHOT_QUEUE_SIZE, EventBus
from wardlight.application.events import GameEnded, GameStarted, LiveTick, PhaseChanged
from wardlight.domain.lifecycle import GamePhase
from wardlight.domain.live_game import LiveSnapshot

AT = datetime(2026, 12, 5, tzinfo=UTC)


def changed(current: GamePhase) -> PhaseChanged:
    return PhaseChanged(previous=GamePhase.IDLE, current=current, at=AT)


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


async def test_handlers_receive_their_type_in_order() -> None:
    bus = EventBus()
    seen: list[PhaseChanged] = []

    async def record(event: PhaseChanged) -> None:
        seen.append(event)

    bus.subscribe(PhaseChanged, record)
    await bus.start()
    bus.publish(changed(GamePhase.CHAMP_SELECT))
    bus.publish(GameStarted(at=AT))
    bus.publish(changed(GamePhase.LOADING))
    await settle()
    await bus.stop()
    assert [event.current for event in seen] == [GamePhase.CHAMP_SELECT, GamePhase.LOADING]


async def test_a_failing_handler_does_not_stop_others(caplog: pytest.LogCaptureFixture) -> None:
    bus = EventBus()
    seen: list[GameStarted] = []

    async def broken(_: GameStarted) -> None:
        raise RuntimeError("boom")

    async def record(event: GameStarted) -> None:
        seen.append(event)

    bus.subscribe(GameStarted, broken)
    bus.subscribe(GameStarted, record)
    await bus.start()
    bus.publish(GameStarted(at=AT))
    bus.publish(GameStarted(at=AT))
    await settle()
    await bus.stop()
    assert len(seen) == 2
    assert "event handler failed" in caplog.text


async def test_streams_drop_their_oldest_event_when_full() -> None:
    bus = EventBus()
    with bus.stream(PhaseChanged, maxsize=2) as stream:
        for phase in (GamePhase.CHAMP_SELECT, GamePhase.LOADING, GamePhase.IN_GAME):
            bus.publish(changed(phase))
        first = await anext(aiter(stream))
        second = await anext(aiter(stream))
    assert isinstance(first, PhaseChanged)
    assert isinstance(second, PhaseChanged)
    assert [first.current, second.current] == [GamePhase.LOADING, GamePhase.IN_GAME]
    bus.publish(changed(GamePhase.POST_GAME))  # closed: nothing to deliver to


async def test_streams_filter_by_type_and_close_is_idempotent() -> None:
    bus = EventBus()
    stream = bus.stream(GameEnded)
    bus.publish(changed(GamePhase.IN_GAME))
    bus.publish(GameEnded(at=AT, game_time_s=1500.0))
    event = await asyncio.wait_for(anext(aiter(stream)), 1)
    assert isinstance(event, GameEnded)
    stream.close()
    stream.close()


def tick(game_time: float) -> LiveTick:
    snapshot = LiveSnapshot(game_time, "CLASSIC", 11, me=None, players=(), events=())
    return LiveTick(snapshot=snapshot, at=AT)


async def test_a_slow_tick_handler_skips_to_the_newest_ticks() -> None:
    bus = EventBus()
    seen: list[float] = []
    release = asyncio.Event()

    async def slow(event: LiveTick) -> None:
        await release.wait()
        seen.append(event.snapshot.game_time_s)

    bus.subscribe(LiveTick, slow)
    await bus.start()
    bus.publish(tick(0.5))
    await settle()  # the handler holds the first tick
    for second in range(1, 11):
        bus.publish(tick(float(second)))
    release.set()
    await settle()
    await bus.stop()
    newest = [float(second) for second in range(11 - SNAPSHOT_QUEUE_SIZE, 11)]
    assert seen == [0.5, *newest]


async def test_other_handlers_never_miss_an_event() -> None:
    bus = EventBus()
    seen: list[GameStarted] = []
    release = asyncio.Event()

    async def slow(event: GameStarted) -> None:
        await release.wait()
        seen.append(event)

    bus.subscribe(GameStarted, slow)
    await bus.start()
    for _ in range(50):
        bus.publish(GameStarted(at=AT))
    release.set()
    await settle()
    await bus.stop()
    assert len(seen) == 50
