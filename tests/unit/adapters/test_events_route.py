import json
from datetime import UTC, datetime

from wardlight.adapters.inbound.api.routes.events import (
    StreamLimiter,
    lifecycle_events,
    phase_event,
)
from wardlight.application.bus import EventBus
from wardlight.application.events import GameStarted, PhaseChanged
from wardlight.domain.lifecycle import GamePhase

AT = datetime(2026, 12, 5, 18, 42, tzinfo=UTC)


def test_limiter_caps_streams_per_client() -> None:
    limiter = StreamLimiter(max_per_client=2)
    assert limiter.acquire("a")
    assert limiter.acquire("a")
    assert not limiter.acquire("a")
    assert limiter.acquire("b")
    limiter.release("a")
    assert limiter.acquire("a")


def test_phase_payload() -> None:
    assert json.loads(phase_event(GamePhase.IDLE)) == {
        "phase": "idle",
        "previous": None,
        "at": None,
    }
    payload = json.loads(phase_event(GamePhase.IN_GAME, GamePhase.LOADING, AT.isoformat()))
    assert payload == {"phase": "in_game", "previous": "loading", "at": "2026-12-05T18:42:00+00:00"}


async def test_lifecycle_events_start_with_the_current_phase() -> None:
    bus = EventBus()
    with bus.stream(PhaseChanged, GameStarted) as stream:
        events = lifecycle_events(stream, lambda: GamePhase.CHAMP_SELECT)
        first = await anext(events)
        bus.publish(GameStarted(at=AT))  # not a phase event: skipped
        bus.publish(PhaseChanged(previous=GamePhase.CHAMP_SELECT, current=GamePhase.LOADING, at=AT))
        second = await anext(events)
    assert first.event == "phase"
    assert json.loads(str(first.data))["phase"] == "champ_select"
    assert json.loads(str(second.data))["previous"] == "champ_select"
