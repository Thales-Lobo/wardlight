"""FastAPI application factory. Receives use cases; knows nothing about outbound adapters."""

from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from wardlight.adapters.inbound.api.errors import install_error_handlers
from wardlight.adapters.inbound.api.routes import (
    catalog,
    events,
    health,
    recordings,
    riot,
    secrets,
    system,
)
from wardlight.adapters.inbound.api.routes import metrics as metrics_routes
from wardlight.adapters.inbound.api.security import SecurityMiddleware, SecurityPolicy
from wardlight.adapters.inbound.api.static import mount_web
from wardlight.application.bus import EventBus
from wardlight.application.catalog import CatalogService
from wardlight.application.doctor import Doctor
from wardlight.application.health import GetHealth
from wardlight.application.recording import GameRecorder, Recordings
from wardlight.application.replay import ReplayService
from wardlight.application.riot import RiotGateway
from wardlight.application.secrets import SecretStore
from wardlight.domain.lifecycle import GamePhase


@dataclass(frozen=True, slots=True)
class ApiDependencies:
    """Use cases the HTTP API calls."""

    get_health: GetHealth
    catalog: CatalogService
    bus: EventBus
    current_phase: Callable[[], GamePhase]
    secrets: SecretStore
    riot: RiotGateway
    recorder: GameRecorder
    recordings: Recordings
    replay: ReplayService
    doctor: Doctor


def create_api(
    deps: ApiDependencies,
    *,
    version: str,
    policy: SecurityPolicy,
    cors_origins: Sequence[str] = (),
    web_dist: Path | None = None,
    metrics: bool = False,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
) -> FastAPI:
    """Build the HTTP API with its security middleware and, optionally, the web app."""
    api = FastAPI(
        title="Wardlight",
        version=version,
        openapi_url="/api/openapi.json",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    install_error_handlers(api)
    api.include_router(health.build_router(deps.get_health), prefix="/api")
    api.include_router(catalog.build_router(deps.catalog), prefix="/api")
    limiter = events.StreamLimiter()
    api.include_router(events.build_router(deps.bus, deps.current_phase, limiter), prefix="/api")
    api.include_router(secrets.build_router(deps.secrets), prefix="/api")
    api.include_router(riot.build_router(deps.riot), prefix="/api")
    api.include_router(
        recordings.build_router(deps.recorder, deps.recordings, deps.replay), prefix="/api"
    )
    api.include_router(system.build_router(deps.doctor), prefix="/api")
    if metrics:
        api.include_router(metrics_routes.build_router(deps.doctor))
    if web_dist is not None:
        mount_web(api, web_dist)
    api.add_middleware(SecurityMiddleware, policy=policy)
    if cors_origins:  # added last = outermost, so preflights are answered before auth
        api.add_middleware(
            CORSMiddleware,
            allow_origins=list(cors_origins),
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )
    return api
