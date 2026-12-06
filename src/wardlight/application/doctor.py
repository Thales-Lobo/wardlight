"""The doctor: checks with a concrete fix, the live probe and runtime figures (SPEC §7.7).

The League client and Live Client checks read what the watcher saw at its last poll instead of
asking again: a second reader would race the watcher and end up in a recording. Every other check
asks its source now. Each check has a time limit, so one slow source never blocks the page.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from wardlight.application.catalog import CatalogService
from wardlight.application.ports.system import ClientLockfile, HostInfo, LocalModels, NetworkProbe
from wardlight.application.replay import ReplayService
from wardlight.application.riot import RiotGateway
from wardlight.application.secrets import SecretStore
from wardlight.application.watcher import GameWatcher
from wardlight.domain.doctor import (
    CheckResult,
    CheckStatus,
    RouteProbe,
    SourceStats,
    disk_status,
    format_bytes,
)
from wardlight.domain.errors import WardlightError
from wardlight.domain.lifecycle import GamePhase
from wardlight.domain.riot import RiotKeyState
from wardlight.domain.secrets import SecretName

CHECK_TIMEOUT_S: Final = 10.0
HOME_PHASE: Final = "None"
"""What the client's gameflow phase says at the home screen."""
LCU, LIVE = "LCU", "Live Client"
OK, INFO, WARN, FAIL = CheckStatus.OK, CheckStatus.INFO, CheckStatus.WARN, CheckStatus.FAIL
_log = logging.getLogger(__name__)
RIOT_KEY_FIX: Final = (
    "Development keys expire every 24 hours: get a new one at developer.riotgames.com and "
    "paste it in the Riot API key card."
)


@dataclass(frozen=True, slots=True)
class GameRoutes:
    """Where the settings say the game sources answer."""

    live_host: str
    live_port: int
    lcu_host: str


@dataclass(frozen=True, slots=True)
class RuntimeFigures:
    """What the System page shows about the running app."""

    sources: list[SourceStats]
    cpu_percent: float
    rss_bytes: int
    database_bytes: int
    uptime_s: float


@dataclass(frozen=True, slots=True)
class Diagnosis:
    """What `wardlight doctor` prints."""

    checks: list[CheckResult]
    routes: list[RouteProbe]

    @property
    def failed(self) -> bool:
        """Whether any check failed."""
        return any(check.status is CheckStatus.FAIL for check in self.checks)


@dataclass(frozen=True, slots=True)
class DoctorSources:
    """Everything the doctor reads (wired in the composition root)."""

    watcher: GameWatcher
    lockfile: ClientLockfile
    replay: ReplayService
    riot: RiotGateway
    catalog: CatalogService
    models: LocalModels
    secrets: SecretStore
    host: HostInfo
    probe: NetworkProbe
    routes: GameRoutes
    data_dir: Path
    database: Path


class Doctor:
    """Checks, probe and runtime figures for the System page and `wardlight doctor`."""

    def __init__(self, sources: DoctorSources, clock: Callable[[], float] = time.monotonic) -> None:
        self._s = sources
        self._clock = clock
        self._started = clock()

    async def checks(self) -> list[CheckResult]:
        """Run every check (concurrently, each within its time limit)."""
        checks: list[tuple[str, str, Callable[[], Awaitable[CheckResult]]]] = [
            ("league_client", "League client", self._league_client),
            ("live_client", "Game (Live Client Data)", self._live_client),
            ("riot_key", "Riot API key", self._riot_key),
            ("data_dragon", "Data Dragon", self._data_dragon),
            ("ollama", "Local models (Ollama)", self._ollama),
            ("anthropic_key", "Anthropic (Claude) API key", self._anthropic_key),
            ("disk", "Disk space", self._disk),
        ]
        return list(await asyncio.gather(*(self._bounded(*check) for check in checks)))

    async def probe(self) -> list[RouteProbe]:
        """Try every host for the Live Client port and the client's lockfile port."""
        routes = self._s.routes
        targets = [(LIVE, routes.live_port, routes.live_host)]
        if (port := await asyncio.to_thread(self._s.lockfile.lockfile_port)) is not None:
            targets.append((LCU, port, routes.lcu_host))
        hosts = self._s.probe.candidates()

        async def attempt(source: str, port: int, configured: str, host: str) -> RouteProbe:
            result = await self._s.probe.connect(host, port)
            return RouteProbe(source, host, port, result, configured=host == configured)

        attempts = [attempt(*target, host) for target in targets for host in hosts]
        return list(await asyncio.gather(*attempts))

    def runtime(self) -> RuntimeFigures:
        """Poll statistics, process CPU and memory, database size and uptime."""
        process = self._s.host.process()
        return RuntimeFigures(
            sources=self._s.watcher.source_stats(),
            cpu_percent=process.cpu_percent,
            rss_bytes=process.rss_bytes,
            database_bytes=self._s.host.file_bytes(self._s.database),
            uptime_s=self._clock() - self._started,
        )

    async def _bounded(
        self, check_id: str, title: str, check: Callable[[], Awaitable[CheckResult]]
    ) -> CheckResult:
        try:
            return await asyncio.wait_for(check(), CHECK_TIMEOUT_S)
        except TimeoutError:
            summary = f"No answer within {CHECK_TIMEOUT_S:.0f} s."
            return CheckResult(check_id, title, WARN, summary, "Run the checks again.")
        except Exception as exc:  # noqa: BLE001 - one broken check must not hide the others
            _log.exception("doctor check failed", extra={"check": check_id})
            summary = f"The check itself failed ({type(exc).__name__})."
            return CheckResult(check_id, title, FAIL, summary, "See the log file for details.")

    def _stats(self, source: str) -> SourceStats | None:
        return next((s for s in self._s.watcher.source_stats() if s.source == source), None)

    async def _league_client(self) -> CheckResult:
        def result(status: CheckStatus, summary: str, fix: str | None = None) -> CheckResult:
            return CheckResult("league_client", "League client", status, summary, fix)

        if self._s.replay.status() is not None:
            return result(INFO, "A replay is running: the game sources show the recording.")
        lockfile = self._s.lockfile.lockfile
        if await asyncio.to_thread(self._s.lockfile.lockfile_port) is None:
            fix = (
                "Start the League client. If it is running, set WARDLIGHT_LCU_LOCKFILE to the "
                "lockfile in its install folder (Docker: mount that folder with LOL_INSTALL_DIR)."
            )
            return result(INFO, f"Not running: no lockfile at {lockfile}.", fix)
        stats = self._stats(LCU)
        if stats is not None and stats.last_error is not None:
            fix = (
                "Run the live probe below. Docker Desktop: set WARDLIGHT_LCU_HOST="
                "host.docker.internal. Docker in WSL: use mirrored networking and the host "
                "network (compose.hostnet.yaml)."
            )
            if "not signed by Riot" in stats.last_error:
                fix = "Something other than the League client answers on that port."
            return result(FAIL, f"The lockfile is there but the client: {stats.last_error}.", fix)
        if (phase := self._s.watcher.client_phase) is not None:
            where = "the home screen" if phase == HOME_PHASE else phase
            return result(OK, f"Connected. Client phase: {where}.")
        return result(INFO, "The lockfile is there; the client has not answered yet.")

    async def _live_client(self) -> CheckResult:
        def result(status: CheckStatus, summary: str, fix: str | None = None) -> CheckResult:
            return CheckResult("live_client", "Game (Live Client Data)", status, summary, fix)

        if self._s.replay.status() is not None:
            return result(INFO, "A replay is running: the game sources show the recording.")
        stats = self._stats(LIVE)
        if stats is not None and stats.last_error is not None:
            fix = (
                "With a game running, run the live probe below and set "
                "WARDLIGHT_LIVE_CLIENT_URL to the route that connects."
            )
            return result(FAIL, f"{stats.last_error}.", fix)
        if self._s.watcher.phase is GamePhase.IN_GAME:
            return result(OK, "The game answers.")
        return result(
            INFO, "No game running. Checked while a game runs (a Practice Tool game is enough)."
        )

    async def _riot_key(self) -> CheckResult:
        status = await self._s.riot.check_key()

        def result(state: CheckStatus, summary: str, fix: str | None = None) -> CheckResult:
            return CheckResult("riot_key", "Riot API key", state, summary, fix)

        match status.state:
            case RiotKeyState.VALID:
                return result(OK, "Accepted by Riot.")
            case RiotKeyState.REJECTED:
                return result(FAIL, "Refused by Riot.", RIOT_KEY_FIX)
            case RiotKeyState.MISSING:
                fix = "Get a key at developer.riotgames.com and paste it in the Riot API key card."
                return result(WARN, "Not set. Post-game reviews need it.", fix)
            case RiotKeyState.UNCHECKED:
                summary = f"Riot could not be asked: {status.detail or 'no answer'}."
                return result(WARN, summary, "Check the internet connection and try again.")

    async def _data_dragon(self) -> CheckResult:
        try:
            catalog = await self._s.catalog.current()
        except WardlightError as exc:
            fix = "Check the internet connection: the catalog is downloaded once per patch."
            return CheckResult("data_dragon", "Data Dragon", FAIL, f"{exc}.", fix)
        summary = (
            f"Patch {catalog.version}: {len(catalog.champions)} champions, "
            f"{len(catalog.items)} items."
        )
        return CheckResult("data_dragon", "Data Dragon", OK, summary)

    async def _ollama(self) -> CheckResult:
        title, url = "Local models (Ollama)", self._s.models.base_url
        try:
            models = await self._s.models.installed()
        except WardlightError:
            fix = (
                "Only needed for local models. Start Ollama (Docker: COMPOSE_PROFILES=local-llm), "
                "or set WARDLIGHT_OLLAMA_URL to where it runs."
            )
            return CheckResult("ollama", title, WARN, f"Not reachable at {url}.", fix)
        if not models:
            fix = "Recommended models arrive with the language model milestone (M3)."
            return CheckResult("ollama", title, INFO, f"Reachable at {url}; no models yet.", fix)
        return CheckResult("ollama", title, OK, f"{len(models)} models at {url}.")

    async def _anthropic_key(self) -> CheckResult:
        title = "Anthropic (Claude) API key"
        status = await asyncio.to_thread(self._s.secrets.status, SecretName.ANTHROPIC_API_KEY)
        if not status.configured:
            summary = "Not set. Optional: only needed to use Claude for a feature."
            return CheckResult("anthropic_key", title, INFO, summary)
        summary = "Set. It is checked when Claude is first used."
        return CheckResult("anthropic_key", title, OK, summary)

    async def _disk(self) -> CheckResult:
        free = await asyncio.to_thread(self._s.host.free_bytes, self._s.data_dir)
        status = disk_status(free)
        fix = None
        if status is not OK:
            fix = "Free some space, or delete old recordings in Settings > Developer."
        summary = f"{format_bytes(free)} free in the data folder."
        return CheckResult("disk", "Disk space", status, summary, fix)
