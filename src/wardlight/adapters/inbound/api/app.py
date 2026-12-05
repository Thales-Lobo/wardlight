"""FastAPI application factory. Receives use cases; knows nothing about outbound adapters."""

from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from wardlight.adapters.inbound.api.routes import events, health
from wardlight.adapters.inbound.api.security import SecurityMiddleware, SecurityPolicy
from wardlight.adapters.inbound.api.static import mount_web
from wardlight.application.bus import EventBus
from wardlight.application.health import GetHealth
from wardlight.domain.lifecycle import GamePhase


@dataclass(frozen=True, slots=True)
class ApiDependencies:
    """Use cases the HTTP API calls."""

    get_health: GetHealth
    bus: EventBus
    current_phase: Callable[[], GamePhase]


def create_api(
    deps: ApiDependencies,
    *,
    version: str,
    policy: SecurityPolicy,
    cors_origins: Sequence[str] = (),
    web_dist: Path | None = None,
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
    api.include_router(health.build_router(deps.get_health), prefix="/api")
    limiter = events.StreamLimiter()
    api.include_router(events.build_router(deps.bus, deps.current_phase, limiter), prefix="/api")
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
