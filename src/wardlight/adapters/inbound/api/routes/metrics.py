"""Optional Prometheus endpoint `GET /metrics` (`WARDLIGHT_METRICS_ENABLED`, off by default).

Same figures as the System page, read at scrape time. It sits under the API's protections: host
allow-list, and the bearer token whenever one is set (docs/SECURITY_MODEL.md, B6).
"""

from collections.abc import Iterator

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily, Metric
from prometheus_client.registry import Collector

from wardlight.application.doctor import Doctor


class _Figures(Collector):
    def __init__(self, doctor: Doctor) -> None:
        self._doctor = doctor

    def collect(self) -> Iterator[Metric]:
        figures = self._doctor.runtime()
        polls = CounterMetricFamily(
            "wardlight_source_polls", "Polls of each game source", labels=["source"]
        )
        errors = CounterMetricFamily(
            "wardlight_source_errors", "Failed polls of each game source", labels=["source"]
        )
        latency = GaugeMetricFamily(
            "wardlight_source_latency_seconds",
            "Average poll latency of each game source",
            labels=["source"],
        )
        for source in figures.sources:
            polls.add_metric([source.source], source.polls)
            errors.add_metric([source.source], source.errors)
            if source.average_latency_ms is not None:
                latency.add_metric([source.source], source.average_latency_ms / 1000)
        yield from (polls, errors, latency)
        yield GaugeMetricFamily(
            "wardlight_process_cpu_percent", "CPU use of the backend", value=figures.cpu_percent
        )
        yield GaugeMetricFamily(
            "wardlight_process_resident_memory_bytes", "Resident memory", value=figures.rss_bytes
        )
        yield GaugeMetricFamily(
            "wardlight_database_bytes", "Size of the database file", value=figures.database_bytes
        )
        yield GaugeMetricFamily("wardlight_uptime_seconds", "Uptime", value=figures.uptime_s)


def build_router(doctor: Doctor) -> APIRouter:
    """Router for `/metrics` (mounted only when enabled)."""
    registry = CollectorRegistry(auto_describe=False)
    registry.register(_Figures(doctor))
    router = APIRouter(tags=["metrics"])

    @router.get("/metrics", operation_id="getMetrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    return router
