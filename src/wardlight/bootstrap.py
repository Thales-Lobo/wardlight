"""Composition root: the only place that knows every concrete class (docs/ARCHITECTURE.md §2)."""

import asyncio
import os
from collections.abc import AsyncIterator, Mapping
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
from wardlight.application.bus import EventBus
from wardlight.application.catalog import CatalogService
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

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await asyncio.to_thread(storage.database.migrate)
        await recorder.load()
        await bus.start()
        if settings.replay_file is not None:
            await replay.start_file(settings.replay_file, settings.replay_speed)
        watching = asyncio.create_task(watcher.run(), name="game-watcher")
        checking = asyncio.create_task(riot.check_key(), name="riot-key-check")
        yield
        for task in (watching, checking):
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        await recorder.close()
        await bus.stop()
        await lcu.aclose()
        await live.aclose()
        await http.aclose()
        await storage.database.dispose()

    get_health = GetHealth(version=__version__, runtime=settings.runtime.value)
    api = create_api(
        ApiDependencies(
            get_health=get_health,
            secrets=secrets,
            bus=bus,
            current_phase=lambda: watcher.phase,
            catalog=catalog,
            riot=riot,
            recorder=recorder,
            recordings=recordings,
            replay=replay,
        ),
        version=__version__,
        policy=build_security_policy(settings),
        cors_origins=DESKTOP_ORIGINS if settings.runtime is Runtime.DESKTOP else (),
        web_dist=settings.resolved_web_dist(),
        lifespan=lifespan,
    )
    return Application(
        settings=settings, api=api, version=__version__, redactor=redactor, storage=storage
    )
