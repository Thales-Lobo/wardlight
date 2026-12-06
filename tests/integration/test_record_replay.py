"""Record a scripted game through the real adapters, replay it, and compare what the app saw.

ADR 0007: nothing above the ports can tell a replay from a real game. The same events (phases,
champion select, ticks, start and end) must come out of both.
"""

import asyncio
import copy
import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2

from tests.conftest import REPO_ROOT
from tests.integration.api_deps import NoGame
from tests.unit.application.test_recording_service import FakeRecordings, FakeSettings
from wardlight.adapters.outbound.lcu.client import CHAMP_SELECT_SESSION, GAMEFLOW_PHASE, LcuClient
from wardlight.adapters.outbound.live_client.client import ALL_GAME_DATA, OPENAPI_SPEC, LiveClient
from wardlight.adapters.outbound.recording.files import read_recording
from wardlight.adapters.outbound.recording.folder import RecordingFolder
from wardlight.application.bus import EventBus
from wardlight.application.events import (
    ChampSelectUpdated,
    Event,
    GameEnded,
    GameStarted,
    LiveTick,
    PhaseChanged,
)
from wardlight.application.recording import GameRecorder, Recordings
from wardlight.application.replay import GameSources, ReplayService
from wardlight.application.watcher import GameWatcher
from wardlight.domain.recording import LIVE_SPEC, ReplaySpeed, SampleSource

FIXTURES = REPO_ROOT / "tests" / "fixtures"
CA = REPO_ROOT / "certs" / "riotgames.pem"
AT = datetime(2026, 12, 6, tzinfo=UTC)
SESSION: dict[str, Any] = json.loads((FIXTURES / "lcu" / "champ_select_session.json").read_text())
GAME: dict[str, Any] = json.loads((FIXTURES / "live_client" / "allgamedata.json").read_text())

type Step = tuple[str | None, dict[str, Any] | None, dict[str, Any] | None]


def session(stage: str) -> dict[str, Any]:
    changed = copy.deepcopy(SESSION)
    changed["timer"]["phase"] = stage
    return changed


def game(game_time: float, *, ended: bool = False) -> dict[str, Any]:
    changed = copy.deepcopy(GAME)
    changed["gameData"]["gameTime"] = game_time
    if ended:
        changed["events"]["Events"].append(
            {"EventID": 99, "EventName": "GameEnd", "EventTime": game_time, "Result": "Win"}
        )
    return changed


STEPS: list[Step] = [
    ("Lobby", None, None),
    ("ChampSelect", session("PLANNING"), None),
    ("ChampSelect", session("PLANNING"), None),
    ("ChampSelect", session("BAN_PICK"), None),
    ("ChampSelect", session("FINALIZATION"), None),
    ("GameStart", None, None),
    ("InProgress", None, game(0.0)),
    *[("InProgress", None, game(float(t))) for t in range(1, 8)],
    ("InProgress", None, game(8.0, ended=True)),
    ("WaitingForStats", None, None),
    ("EndOfGame", None, None),
    ("Lobby", None, None),
    ("Lobby", None, None),
]


class Script:
    """The League client and the game, answering from the current step."""

    def __init__(self) -> None:
        self.index = 0

    def lcu(self, request: httpx2.Request) -> httpx2.Response:
        phase, selected, _ = STEPS[self.index]
        if request.url.path == GAMEFLOW_PHASE and phase is not None:
            return httpx2.Response(200, json=phase)
        if request.url.path == CHAMP_SELECT_SESSION and selected is not None:
            return httpx2.Response(200, json=selected)
        return httpx2.Response(404)

    def live(self, request: httpx2.Request) -> httpx2.Response:
        _, _, data = STEPS[self.index]
        if request.url.path == OPENAPI_SPEC:
            return httpx2.Response(200, json={"openapi": "3.0.0", "paths": {}})
        if request.url.path == ALL_GAME_DATA and data is not None:
            return httpx2.Response(200, json=data)
        raise httpx2.ConnectError("no game", request=request)


def observed(events: list[Event]) -> list[object]:
    """What the features would see, without the wall-clock times."""
    seen: list[object] = []
    for event in events:
        if isinstance(event, PhaseChanged):
            seen.append(("phase", event.previous, event.current))
        elif isinstance(event, ChampSelectUpdated):
            seen.append(("select", event.session))
        elif isinstance(event, LiveTick):
            seen.append(("tick", event.snapshot))
        elif isinstance(event, GameStarted):
            seen.append("started")
        elif isinstance(event, GameEnded):
            seen.append(("ended", event.game_time_s))
    return seen


def capturing_bus() -> tuple[EventBus, list[Event]]:
    bus, events = EventBus(), []
    original = bus.publish

    def capture(event: Event) -> None:
        events.append(event)
        original(event)

    bus.publish = capture  # type: ignore[method-assign]
    return bus, events


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


async def record(tmp_path: Path) -> tuple[list[Event], FakeRecordings]:
    script, index = Script(), FakeRecordings()
    lockfile = tmp_path / "lockfile"
    lockfile.write_text("LeagueClient:1:54321:canary-lcu-password-0001:https", encoding="utf-8")
    clock = Clock()
    recorder = GameRecorder(
        RecordingFolder(tmp_path),
        index,
        FakeSettings(),
        app_version="test",
        poll_interval_s=1.0,
        forced=True,
        clock=clock,
        now=lambda: AT,
    )
    lcu = LcuClient(
        lockfile,
        ca_path=CA,
        on_secret_seen=lambda _: None,
        transport=httpx2.MockTransport(script.lcu),
        sink=recorder,
    )
    live = LiveClient(
        "https://127.0.0.1:2999",
        ca_path=CA,
        transport=httpx2.MockTransport(script.live),
        sink=recorder,
    )
    bus, events = capturing_bus()
    bus.subscribe(PhaseChanged, recorder.on_phase)
    await bus.start()
    watcher = GameWatcher(lcu, live, bus, now=lambda: AT)
    for step in range(len(STEPS)):
        script.index = step
        await watcher.poll_once()
        await settle()
        clock.now += 1.0
    for _ in range(200):  # the file is closed in a worker thread when the cycle ends
        if index.items:
            break
        await asyncio.sleep(0.01)
    await bus.stop()
    await lcu.aclose()
    await live.aclose()
    return events, index


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


async def test_a_replayed_game_looks_the_same_as_the_recorded_one(tmp_path: Path) -> None:
    recorded, index = await record(tmp_path)
    (info,) = index.items
    path = tmp_path / "recordings" / info.file_name
    header, samples = read_recording(path)
    written = list(samples)
    assert not header.anonymized
    assert sum(s.endpoint == LIVE_SPEC for s in written) == 1  # the spec, once per game
    # The League client's samples went through the allow-list; no credential is ever written.
    client_samples = json.dumps([s.data for s in written if s.source is SampleSource.LCU])
    assert "canary" not in client_samples.lower()
    assert b"canary-lcu-password" not in gzip.decompress(path.read_bytes())

    bus, replayed = capturing_bus()
    sources = GameSources(NoGame(), NoGame())  # the replay answers instead
    watcher = GameWatcher(sources, sources, bus, now=lambda: AT)
    folder = RecordingFolder(tmp_path)
    recorder = GameRecorder(folder, index, FakeSettings(), app_version="test", poll_interval_s=1.0)
    service = ReplayService(sources, folder, Recordings(folder, index), recorder, watcher)
    await service.start(info.file_name, ReplaySpeed.INSTANT)
    for _ in range(len(written) + 3):
        await watcher.poll_once()
    status = service.status()
    assert status is not None
    assert status.finished

    assert observed(replayed) == observed(recorded)
    assert ("ended", 7.0) in observed(replayed)
