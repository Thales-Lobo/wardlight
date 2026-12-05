"""Composition root: the only place that knows every concrete class (docs/ARCHITECTURE.md §2)."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass

from fastapi import FastAPI

from wardlight import __version__
from wardlight.adapters.inbound.api.app import ApiDependencies, create_api
from wardlight.adapters.inbound.api.security import SecurityPolicy
from wardlight.adapters.outbound.game.unavailable import NoClient, NoLiveGame
from wardlight.adapters.outbound.storage.database import DATABASE_FILE, Database
from wardlight.adapters.outbound.storage.raw_store import GzipJsonRawStore
from wardlight.adapters.outbound.storage.repositories import (
    SqlAccountRepository,
    SqlRecordingRepository,
    SqlSettingsRepository,
)
from wardlight.application.bus import EventBus
from wardlight.application.health import GetHealth
from wardlight.application.watcher import GameWatcher
from wardlight.config import DESKTOP_ORIGINS, Runtime, Settings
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


def build_application(settings: Settings) -> Application:
    """Build the application object graph from settings."""
    storage = build_storage(settings)
    bus = EventBus()
    # The LCU (#14) and Live Client (#13) adapters replace these stand-ins.
    watcher = GameWatcher(NoClient(), NoLiveGame(), bus)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await asyncio.to_thread(storage.database.migrate)
        await bus.start()
        watching = asyncio.create_task(watcher.run(), name="game-watcher")
        yield
        watching.cancel()
        with suppress(asyncio.CancelledError):
            await watching
        await bus.stop()
        await storage.database.dispose()

    get_health = GetHealth(version=__version__, runtime=settings.runtime.value)
    api = create_api(
        ApiDependencies(get_health=get_health, bus=bus, current_phase=lambda: watcher.phase),
        version=__version__,
        policy=build_security_policy(settings),
        cors_origins=DESKTOP_ORIGINS if settings.runtime is Runtime.DESKTOP else (),
        web_dist=settings.resolved_web_dist(),
        lifespan=lifespan,
    )
    known = [settings.api_token.get_secret_value()] if settings.api_token else []
    return Application(
        settings=settings,
        api=api,
        version=__version__,
        redactor=SecretRedactor(known),
        storage=storage,
    )
