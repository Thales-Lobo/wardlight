"""Use case: report that the backend is running."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class HealthReport:
    """Liveness information returned by `/api/health`."""

    status: Literal["ok"]
    version: str
    runtime: str


class GetHealth:
    """Return a health report for this process."""

    def __init__(self, *, version: str, runtime: str) -> None:
        self._report = HealthReport(status="ok", version=version, runtime=runtime)

    def __call__(self) -> HealthReport:
        """Build the report."""
        return self._report
