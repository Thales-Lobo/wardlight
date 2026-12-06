"""`/api/system`: the doctor's checks, the live probe and runtime figures (System page, SPEC §7.7).

Checks and the probe are `POST`: they reach out to the sources. Responses carry no secrets: the
Anthropic key check reports only whether a key is set.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from wardlight.application.doctor import Doctor
from wardlight.domain.doctor import CheckStatus, RouteResult


class CheckOut(BaseModel):
    """One check, with what to do when it is not ok."""

    id: str
    title: str
    status: CheckStatus
    summary: str
    fix: str | None


class RouteOut(BaseModel):
    """One route to a game source."""

    source: str
    host: str
    port: int
    result: RouteResult
    configured: bool


class SourceOut(BaseModel):
    """Polls of one game source."""

    source: str
    polls: int
    errors: int
    error_rate: float
    last_latency_ms: float | None
    average_latency_ms: float | None
    last_error: str | None


class RuntimeOut(BaseModel):
    """The running app."""

    sources: list[SourceOut]
    cpu_percent: float
    rss_bytes: int
    database_bytes: int
    uptime_s: float


def build_router(doctor: Doctor) -> APIRouter:
    """Router for the System page."""
    router = APIRouter(prefix="/system", tags=["system"])

    @router.post("/checks", operation_id="runChecks")
    async def run_checks() -> list[CheckOut]:
        return [
            CheckOut(id=c.id, title=c.title, status=c.status, summary=c.summary, fix=c.fix)
            for c in await doctor.checks()
        ]

    @router.post("/probe", operation_id="probeRoutes")
    async def probe() -> list[RouteOut]:
        return [
            RouteOut(
                source=r.source, host=r.host, port=r.port, result=r.result, configured=r.configured
            )
            for r in await doctor.probe()
        ]

    @router.get("/runtime", operation_id="getRuntime")
    def runtime() -> RuntimeOut:
        figures = doctor.runtime()
        sources = [
            SourceOut(
                source=s.source,
                polls=s.polls,
                errors=s.errors,
                error_rate=s.error_rate,
                last_latency_ms=s.last_latency_ms,
                average_latency_ms=s.average_latency_ms,
                last_error=s.last_error,
            )
            for s in figures.sources
        ]
        return RuntimeOut(
            sources=sources,
            cpu_percent=figures.cpu_percent,
            rss_bytes=figures.rss_bytes,
            database_bytes=figures.database_bytes,
            uptime_s=figures.uptime_s,
        )

    return router
