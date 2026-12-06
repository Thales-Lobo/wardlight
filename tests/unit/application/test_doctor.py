import asyncio
from pathlib import Path

import pytest

from tests.unit.application.test_catalog_service import FakeSource
from tests.unit.application.test_riot_gateway import make as make_riot
from tests.unit.application.test_secret_store import FakeBackend
from wardlight.application import doctor as doctor_module
from wardlight.application.bus import EventBus
from wardlight.application.catalog import CatalogService
from wardlight.application.doctor import Diagnosis, Doctor, DoctorSources, GameRoutes
from wardlight.application.ports.system import ProcessFigures
from wardlight.application.secrets import SecretStore
from wardlight.application.watcher import GameWatcher
from wardlight.domain.champ_select import ChampSelect
from wardlight.domain.doctor import DISK_FAIL_BYTES, CheckResult, CheckStatus, RouteResult
from wardlight.domain.errors import AuthError, SourceUnavailableError, WardlightError
from wardlight.domain.live_game import LiveSnapshot
from wardlight.domain.secrets import SecretSource

OK, INFO, WARN, FAIL = CheckStatus.OK, CheckStatus.INFO, CheckStatus.WARN, CheckStatus.FAIL
GiB = 1024**3


class Sources:
    """League client and game answers (or failures) for the watcher."""

    def __init__(self) -> None:
        self.phase: str | None = "Lobby"
        self.phase_error: WardlightError | None = None
        self.game: LiveSnapshot | None = None
        self.game_error: WardlightError | None = None

    async def gameflow_phase(self) -> str | None:
        if self.phase_error is not None:
            raise self.phase_error
        return self.phase

    async def champ_select(self) -> ChampSelect | None:
        return None

    async def snapshot(self) -> LiveSnapshot | None:
        if self.game_error is not None:
            raise self.game_error
        return self.game


class Lockfile:
    lockfile = Path("C:/Riot Games/League of Legends/lockfile")

    def __init__(self, port: int | None = 54321) -> None:
        self.port = port

    def lockfile_port(self) -> int | None:
        return self.port


class Replay:
    def __init__(self, running: bool = False) -> None:
        self.running = running

    def status(self) -> object | None:
        return object() if self.running else None


class Models:
    base_url = "http://127.0.0.1:11434"

    def __init__(self, models: list[str] | None = None) -> None:
        self.models = models

    async def installed(self) -> list[str]:
        if self.models is None:
            raise SourceUnavailableError("Ollama", "cannot reach it")
        return self.models


class HostFigures:
    def __init__(self, free: int = 50 * GiB) -> None:
        self.free = free

    def free_bytes(self, path: Path) -> int:
        return self.free

    def file_bytes(self, path: Path) -> int:
        return 4096

    def process(self) -> ProcessFigures:
        return ProcessFigures(cpu_percent=1.5, rss_bytes=120 * 1024**2)


class Probe:
    def __init__(self) -> None:
        self.tried: list[tuple[str, int]] = []

    def candidates(self) -> list[str]:
        return ["127.0.0.1", "host.docker.internal"]

    async def connect(self, host: str, port: int) -> RouteResult:
        self.tried.append((host, port))
        return RouteResult.CONNECTS if host == "127.0.0.1" else RouteResult.UNRESOLVED


class Setup:
    """A doctor over fakes; tweak a field, then call `run`."""

    def __init__(self) -> None:
        self.sources = Sources()
        self.watcher = GameWatcher(self.sources, self.sources, EventBus())
        self.lockfile = Lockfile()
        self.replay = Replay()
        self.riot_key: str | None = "RGAPI-00000000-0000-0000-0000-000000000000"
        self.riot_error: WardlightError | None = None
        self.catalog = FakeSource(["16.23.1"], [])
        self.models = Models(["llama3.2:3b"])
        self.anthropic: str | None = None
        self.host = HostFigures()
        self.probe = Probe()

    def doctor(self) -> Doctor:
        riot, fake_riot, _ = make_riot(key=self.riot_key)
        fake_riot.error = self.riot_error
        values = {} if self.anthropic is None else {"anthropic_api_key": self.anthropic}
        backend = FakeBackend(SecretSource.FILE, writable=True, values=values)
        return Doctor(
            DoctorSources(
                watcher=self.watcher,
                lockfile=self.lockfile,
                replay=self.replay,  # type: ignore[arg-type]
                riot=riot,
                catalog=CatalogService(self.catalog),
                models=self.models,
                secrets=SecretStore([backend], on_secret_seen=lambda _: None),
                host=self.host,
                probe=self.probe,
                routes=GameRoutes("127.0.0.1", 2999, "127.0.0.1"),
                data_dir=Path("data"),
                database=Path("data/wardlight.db"),
            ),
            clock=lambda: 100.0,
        )

    async def run(self) -> dict[str, CheckResult]:
        await self.watcher.poll_once()
        return {check.id: check for check in await self.doctor().checks()}


async def test_a_healthy_setup() -> None:
    setup = Setup()
    setup.sources.phase = "None"
    checks = await setup.run()
    statuses = {check_id: check.status for check_id, check in checks.items()}
    assert statuses == {
        "league_client": OK,
        "live_client": INFO,  # no game running
        "riot_key": OK,
        "data_dragon": OK,
        "ollama": OK,
        "anthropic_key": INFO,  # optional
        "disk": OK,
    }
    assert checks["league_client"].summary == "Connected. Client phase: the home screen."
    assert checks["data_dragon"].summary.startswith("Patch 16.23.1:")
    assert all(check.fix is None for check in checks.values() if check.status is OK)


async def test_the_league_client_not_running_or_not_reachable() -> None:
    setup = Setup()
    setup.lockfile.port = None
    checks = await setup.run()
    assert checks["league_client"].status is INFO
    assert "no lockfile at C:/Riot Games" in checks["league_client"].summary
    setup = Setup()
    setup.sources.phase_error = SourceUnavailableError("LCU", "no answer in time")
    check = (await setup.run())["league_client"]
    assert check.status is FAIL
    assert "LCU unavailable: no answer in time" in check.summary
    assert check.fix is not None
    assert "live probe" in check.fix
    setup.sources.phase_error = SourceUnavailableError("LCU", "certificate not signed by Riot")
    check = (await setup.run())["league_client"]
    assert check.fix == "Something other than the League client answers on that port."


async def test_the_game_in_game_failing_and_during_a_replay() -> None:
    setup = Setup()
    setup.sources.phase = "InProgress"
    setup.sources.game = LiveSnapshot(60.0, "CLASSIC", 11, None, (), ())
    assert (await setup.run())["live_client"].status is OK
    setup.sources.game_error = SourceUnavailableError("Live Client", "no answer in time")
    check = (await setup.run())["live_client"]
    assert check.status is FAIL
    assert check.fix is not None
    assert "WARDLIGHT_LIVE_CLIENT_URL" in check.fix
    setup.replay.running = True
    checks = await setup.run()
    assert checks["live_client"].status is INFO
    assert checks["league_client"].status is INFO


@pytest.mark.parametrize(
    ("key", "error", "status"),
    [
        (None, None, WARN),
        ("RGAPI-00000000-0000-0000-0000-000000000000", AuthError("Riot API", "HTTP 403"), FAIL),
        (
            "RGAPI-00000000-0000-0000-0000-000000000000",
            SourceUnavailableError("Riot API", "offline"),
            WARN,
        ),
    ],
)
async def test_riot_key_states(
    key: str | None, error: WardlightError | None, status: CheckStatus
) -> None:
    setup = Setup()
    setup.riot_key, setup.riot_error = key, error
    check = (await setup.run())["riot_key"]
    assert check.status is status
    assert check.fix is not None


async def test_data_dragon_models_keys_and_disk() -> None:
    setup = Setup()
    setup.catalog.online = False
    setup.models = Models(None)
    setup.anthropic = "sk-ant-api03-" + "a" * 90
    setup.host = HostFigures(free=DISK_FAIL_BYTES - 1)
    checks = await setup.run()
    assert checks["data_dragon"].status is FAIL
    assert checks["ollama"].status is WARN
    assert "WARDLIGHT_OLLAMA_URL" in (checks["ollama"].fix or "")
    assert checks["anthropic_key"].status is OK
    assert "sk-ant" not in checks["anthropic_key"].summary
    assert checks["disk"].status is FAIL
    assert checks["disk"].fix is not None
    setup = Setup()
    setup.models = Models([])
    setup.host = HostFigures(free=GiB // 2)
    checks = await setup.run()
    assert checks["ollama"].status is INFO
    assert checks["disk"].status is WARN


async def test_a_slow_check_times_out_without_blocking_the_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class SlowModels(Models):
        async def installed(self) -> list[str]:
            await asyncio.sleep(1)
            return []

    monkeypatch.setattr(doctor_module, "CHECK_TIMEOUT_S", 0.01)
    setup = Setup()
    setup.models = SlowModels()
    checks = await setup.run()
    assert checks["ollama"].status is WARN
    assert checks["ollama"].summary.startswith("No answer within")
    assert checks["disk"].status is OK


async def test_the_probe_tries_every_host_for_both_ports() -> None:
    setup = Setup()
    routes = await setup.doctor().probe()
    assert [(r.source, r.host, r.port, r.result, r.configured) for r in routes] == [
        ("Live Client", "127.0.0.1", 2999, RouteResult.CONNECTS, True),
        ("Live Client", "host.docker.internal", 2999, RouteResult.UNRESOLVED, False),
        ("LCU", "127.0.0.1", 54321, RouteResult.CONNECTS, True),
        ("LCU", "host.docker.internal", 54321, RouteResult.UNRESOLVED, False),
    ]
    setup.lockfile.port = None
    assert {r.source for r in await setup.doctor().probe()} == {"Live Client"}


async def test_runtime_figures() -> None:
    setup = Setup()
    await setup.watcher.poll_once()
    figures = setup.doctor().runtime()
    assert [s.source for s in figures.sources] == ["LCU"]
    assert (figures.cpu_percent, figures.rss_bytes, figures.database_bytes) == (
        1.5,
        120 * 1024**2,
        4096,
    )
    assert figures.uptime_s == 0.0


def test_a_diagnosis_fails_when_any_check_fails() -> None:
    ok = CheckResult("disk", "Disk space", OK, "fine")
    failed = CheckResult("riot_key", "Riot API key", FAIL, "refused", "renew")
    assert not Diagnosis([ok], []).failed
    assert Diagnosis([ok, failed], []).failed


async def test_a_check_that_breaks_is_reported_and_logged(caplog: pytest.LogCaptureFixture) -> None:
    class BrokenModels(Models):
        async def installed(self) -> list[str]:
            raise RuntimeError("bug")

    setup = Setup()
    setup.models = BrokenModels()
    checks = await setup.run()
    assert checks["ollama"].status is FAIL
    assert checks["ollama"].summary == "The check itself failed (RuntimeError)."
    assert "doctor check failed" in caplog.text
    assert checks["disk"].status is OK
