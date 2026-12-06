"""Composition root: the only place that knows every concrete class (docs/ARCHITECTURE.md §2)."""

import asyncio
import os
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass

import httpx2
from dotenv import dotenv_values
from fastapi import FastAPI

from wardlight import __version__
from wardlight.adapters.inbound.api.app import ApiDependencies, create_api
from wardlight.adapters.inbound.api.security import SecurityPolicy
from wardlight.adapters.outbound.ddragon.client import DataDragon
from wardlight.adapters.outbound.lcu.client import LcuClient
from wardlight.adapters.outbound.live_client.client import LiveClient
from wardlight.adapters.outbound.llm.ollama import OllamaServer
from wardlight.adapters.outbound.recording.folder import RecordingFolder
from wardlight.adapters.outbound.riot_api.client import RiotApiClient
from wardlight.adapters.outbound.secrets.credential_manager import CredentialManagerSecrets
from wardlight.adapters.outbound.secrets.file_store import SECRETS_FILE, FileSecrets
from wardlight.adapters.outbound.secrets.readonly import DockerSecrets, EnvironmentSecrets
from wardlight.adapters.outbound.storage.database import DATABASE_FILE, Database
from wardlight.adapters.outbound.storage.raw_store import GzipJsonRawStore
from wardlight.adapters.outbound.storage.repositories import (
    SqlAccountRepository,
    SqlRecordingRepository,
    SqlSettingsRepository,
)
from wardlight.adapters.outbound.system.host import Host
from wardlight.adapters.outbound.system.routes import RouteProber
from wardlight.application.bus import EventBus
from wardlight.application.catalog import CatalogService
from wardlight.application.doctor import Diagnosis, Doctor, DoctorSources, GameRoutes
from wardlight.application.events import PhaseChanged
from wardlight.application.health import GetHealth
from wardlight.application.ports.secrets import SecretBackend
from wardlight.application.recording import GameRecorder, Recordings
from wardlight.application.replay import GameSources, ReplayService
from wardlight.application.riot import RiotGateway
from wardlight.application.secrets import SecretStore
from wardlight.application.watcher import GameWatcher
from wardlight.config import DESKTOP_ORIGINS, Runtime, Settings
from wardlight.domain.secrets import SecretName
from wardlight.logging_config import SecretRedactor, configure_logging

LIVE_CLIENT_PORT = 2999


@dataclass(frozen=True, slots=True)
class Storage:
    """Persistence adapters sharing one database."""

    database: Database
    accounts: SqlAccountRepository
    settings: SqlSettingsRepository
    recordings: SqlRecordingRepository
    raw: GzipJsonRawStore


def build_storage(settings: Settings) -> Storage:
    """Database and repositories in the data directory."""
    database = Database(settings.data_dir / DATABASE_FILE)
    return Storage(
        database=database,
        accounts=SqlAccountRepository(database.sessions),
        settings=SqlSettingsRepository(database.sessions),
        recordings=SqlRecordingRepository(database.sessions),
        raw=GzipJsonRawStore(settings.data_dir),
    )


@dataclass(frozen=True, slots=True)
class Application:
    """The wired object graph used by the entry points."""

    settings: Settings
    api: FastAPI
    version: str
    redactor: SecretRedactor
    storage: Storage
    doctor: Doctor
    watcher: GameWatcher
    closers: tuple[Callable[[], Awaitable[None]], ...]

    async def diagnose(self, *, probe: bool) -> Diagnosis:
        """`wardlight doctor`: poll the sources once, run the checks (and the probe), clean up."""
        await asyncio.to_thread(self.storage.database.migrate)
        try:
            await self.watcher.poll_once()
            checks = await self.doctor.checks()
            routes = await self.doctor.probe() if probe else []
        finally:
            for close in self.closers:
                await close()
        return Diagnosis(checks, routes)

    def prepare_runtime(self) -> None:
        """Create the data directory and configure logging (side effects kept out of building)."""
        self.settings.data_dir.mkdir(parents=True, exist_ok=True)
        configure_logging(
            level=self.settings.log_level,
            fmt=self.settings.log_format,
            log_dir=self.settings.log_dir,
            redactor=self.redactor,
        )


def build_security_policy(settings: Settings) -> SecurityPolicy:
    """Security policy for the current runtime mode."""
    desktop = settings.runtime is Runtime.DESKTOP
    origins = [*settings.browser_origins(), *(DESKTOP_ORIGINS if desktop else ())]
    hosts = (
        frozenset() if settings.lan_access else frozenset(h.lower() for h in settings.allowed_hosts)
    )
    token = settings.api_token.get_secret_value() if settings.api_token else None
    return SecurityPolicy(allowed_hosts=hosts, allowed_origins=frozenset(origins), token=token)


def process_environment(settings: Settings) -> dict[str, str]:
    """Environment variables, plus `.env` in native (development) runs, as Docker Compose does."""
    dotenv = dotenv_values(".env") if settings.runtime is Runtime.NATIVE else {}
    return {**{k: v for k, v in dotenv.items() if v is not None}, **os.environ}


def build_secret_store(
    settings: Settings, redactor: SecretRedactor, environ: Mapping[str, str]
) -> SecretStore:
    """Environment and Docker secrets first; then Credential Manager (desktop) or the 0600 file."""
    writable: SecretBackend = (
        CredentialManagerSecrets()
        if settings.runtime is Runtime.DESKTOP
        else FileSecrets(settings.data_dir / SECRETS_FILE)
    )
    backends: list[SecretBackend] = [EnvironmentSecrets(environ), DockerSecrets(), writable]
    return SecretStore(backends, on_secret_seen=redactor.add)


@dataclass(frozen=True, slots=True)
class Game:
    """The game sources and what reads, records and replays them."""

    lcu: LcuClient
    live: LiveClient
    recorder: GameRecorder
    watcher: GameWatcher
    recordings: Recordings
    replay: ReplayService


def build_game(
    settings: Settings, redactor: SecretRedactor, storage: Storage, bus: EventBus
) -> Game:
    """Game adapters (recording to the recorder), the watcher, recordings and replay."""
    folder = RecordingFolder(settings.data_dir)
    recorder = GameRecorder(
        folder,
        storage.recordings,
        storage.settings,
        app_version=__version__,
        poll_interval_s=settings.poll_interval_s,
        forced=settings.record_games,
    )
    lcu = LcuClient(
        settings.lcu_lockfile,
        ca_path=settings.riot_ca_path,
        on_secret_seen=redactor.add,
        host=settings.lcu_host,
        sink=recorder,
    )
    live = LiveClient(settings.live_client_url, ca_path=settings.riot_ca_path, sink=recorder)
    sources = GameSources(lcu, live)
    watcher = GameWatcher(sources, sources, bus, interval_s=settings.poll_interval_s)
    recordings = Recordings(folder, storage.recordings)
    replay = ReplayService(sources, folder, recordings, recorder, watcher)
    bus.subscribe(PhaseChanged, recorder.on_phase)
    return Game(lcu, live, recorder, watcher, recordings, replay)


def build_doctor(
    settings: Settings,
    game: Game,
    *,
    riot: RiotGateway,
    catalog: CatalogService,
    secrets: SecretStore,
    models: OllamaServer,
) -> Doctor:
    """The System page's checks, probe and runtime figures."""
    live_url = httpx2.URL(settings.live_client_url)
    routes = GameRoutes(live_url.host, live_url.port or LIVE_CLIENT_PORT, settings.lcu_host)
    sources = DoctorSources(
        watcher=game.watcher,
        lockfile=game.lcu,
        replay=game.replay,
        riot=riot,
        catalog=catalog,
        models=models,
        secrets=secrets,
        host=Host(),
        probe=RouteProber(),
        routes=routes,
        data_dir=settings.data_dir,
        database=settings.data_dir / DATABASE_FILE,
    )
    return Doctor(sources)


def build_application(settings: Settings, environ: Mapping[str, str] | None = None) -> Application:
    """Build the application object graph. `environ` defaults to `os.environ` (no `.env`)."""
    known = [settings.api_token.get_secret_value()] if settings.api_token else []
    redactor = SecretRedactor(known)
    secrets = build_secret_store(settings, redactor, os.environ if environ is None else environ)
    storage = build_storage(settings)
    http = httpx2.AsyncClient(headers={"User-Agent": f"Wardlight/{__version__}"})
    catalog = CatalogService(DataDragon(http, settings.data_dir / "ddragon"))
    riot_api = RiotApiClient(
        http, key=lambda: asyncio.to_thread(secrets.get, SecretName.RIOT_API_KEY)
    )
    riot = RiotGateway(riot_api, secrets, storage.accounts)
    bus = EventBus()
    game = build_game(settings, redactor, storage, bus)
    ollama = OllamaServer(settings.ollama_url)
    doctor = build_doctor(
        settings, game, riot=riot, catalog=catalog, secrets=secrets, models=ollama
    )
    closers = (
        game.lcu.aclose,
        game.live.aclose,
        ollama.aclose,
        http.aclose,
        storage.database.dispose,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await asyncio.to_thread(storage.database.migrate)
        await game.recorder.load()
        await bus.start()
        if settings.replay_file is not None:
            await game.replay.start_file(settings.replay_file, settings.replay_speed)
        watching = asyncio.create_task(game.watcher.run(), name="game-watcher")
        checking = asyncio.create_task(riot.check_key(), name="riot-key-check")
        yield
        for task in (watching, checking):
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        await game.recorder.close()
        await bus.stop()
        for close in closers:
            await close()

    get_health = GetHealth(version=__version__, runtime=settings.runtime.value)
    api = create_api(
        ApiDependencies(
            get_health=get_health,
            secrets=secrets,
            bus=bus,
            current_phase=lambda: game.watcher.phase,
            catalog=catalog,
            riot=riot,
            recorder=game.recorder,
            recordings=game.recordings,
            replay=game.replay,
            doctor=doctor,
        ),
        version=__version__,
        policy=build_security_policy(settings),
        cors_origins=DESKTOP_ORIGINS if settings.runtime is Runtime.DESKTOP else (),
        web_dist=settings.resolved_web_dist(),
        metrics=settings.metrics_enabled,
        lifespan=lifespan,
    )
    return Application(
        settings=settings,
        api=api,
        version=__version__,
        redactor=redactor,
        storage=storage,
        doctor=doctor,
        watcher=game.watcher,
        closers=closers,
    )
