"""`GET /api/health`."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from wardlight.application.health import GetHealth


class HealthOut(BaseModel):
    """Health response."""

    status: Literal["ok"]
    version: str
    runtime: str


def build_router(get_health: GetHealth) -> APIRouter:
    """Router for the health endpoint."""
    router = APIRouter(tags=["system"])

    @router.get("/health", operation_id="getHealth")
    def health() -> HealthOut:
        report = get_health()
        return HealthOut(status=report.status, version=report.version, runtime=report.runtime)

    return router
