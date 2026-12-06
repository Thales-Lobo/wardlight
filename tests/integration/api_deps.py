"""API dependencies for route tests: everything empty and offline unless a test overrides it."""

from pathlib import Path
from typing import Any

from tests.unit.application.test_catalog_service import FakeSource
from tests.unit.application.test_doctor import Setup as DoctorSetup
from tests.unit.application.test_recording_service import FakeRecordings, FakeSettings
from tests.unit.application.test_riot_gateway import make as make_riot
from wardlight.adapters.inbound.api.app import ApiDependencies
from wardlight.adapters.outbound.recording.folder import RecordingFolder
from wardlight.application.bus import EventBus
from wardlight.application.catalog import CatalogService
from wardlight.application.health import GetHealth
from wardlight.application.recording import GameRecorder, Recordings
from wardlight.application.replay import GameSources, ReplayService
from wardlight.application.secrets import SecretStore
from wardlight.application.watcher import GameWatcher
from wardlight.domain.champ_select import ChampSelect
from wardlight.domain.lifecycle import GamePhase
from wardlight.domain.live_game import LiveSnapshot


class NoGame:
    """Game sources that never answer."""

    async def gameflow_phase(self) -> str | None:
        return None

    async def champ_select(self) -> ChampSelect | None:
        return None

    async def snapshot(self) -> LiveSnapshot | None:
        return None


def dependencies(
    data_dir: Path | None = None, index: FakeRecordings | None = None, **overrides: Any
) -> ApiDependencies:
    """Offline dependencies; recordings live in `data_dir` and are indexed in `index`."""
    folder = RecordingFolder(data_dir or Path("unused-data-dir"))
    index = index or FakeRecordings()
    recorder = GameRecorder(folder, index, FakeSettings(), app_version="test", poll_interval_s=1.0)
    sources = GameSources(NoGame(), NoGame())
    recordings = Recordings(folder, index)
    watcher = GameWatcher(sources, sources, EventBus())
    defaults: dict[str, Any] = {
        "get_health": GetHealth(version="1.0.0", runtime="native"),
        "secrets": SecretStore([], on_secret_seen=lambda _: None),
        "bus": EventBus(),
        "current_phase": lambda: GamePhase.IDLE,
        "catalog": CatalogService(FakeSource([], [])),
        "riot": make_riot(key=None)[0],
        "recorder": recorder,
        "recordings": recordings,
        "replay": ReplayService(sources, folder, recordings, recorder, watcher),
        "doctor": DoctorSetup().doctor(),
    }
    return ApiDependencies(**{**defaults, **overrides})
