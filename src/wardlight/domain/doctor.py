"""The doctor's findings: checks with a fix, routes to the game, runtime figures (SPEC §7.7).

Checks only describe what was found; the application decides what to run and the UI shows it.
"""

from dataclasses import dataclass
from enum import StrEnum

DISK_WARN_BYTES = 1024**3
"""Below 1 GiB free in the data folder a recorded game or a match import may not fit."""
DISK_FAIL_BYTES = 200 * 1024**2


class CheckStatus(StrEnum):
    """How a check went. `info` is neither good nor bad: not applicable now, or optional."""

    OK = "ok"
    INFO = "info"
    WARN = "warn"
    FAIL = "fail"


@dataclass(frozen=True, slots=True)
class CheckResult:
    """One check: what was found and, when something is wrong, what to do."""

    id: str
    title: str
    status: CheckStatus
    summary: str
    fix: str | None = None


class RouteResult(StrEnum):
    """What a connection attempt to one host and port found."""

    CONNECTS = "connects"
    REFUSED = "refused"
    TIMEOUT = "timeout"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True, slots=True)
class RouteProbe:
    """A route to a game source: which host and port, and whether it connects."""

    source: str
    host: str
    port: int
    result: RouteResult
    configured: bool
    """The host the settings use for this source."""


@dataclass(frozen=True, slots=True)
class SourceStats:
    """Polls of one game source since the app started."""

    source: str
    polls: int
    errors: int
    last_latency_ms: float | None
    average_latency_ms: float | None
    last_error: str | None = None
    """Why the last poll failed; None when it answered."""

    @property
    def error_rate(self) -> float:
        """Failed polls over all polls (0 before the first poll)."""
        return self.errors / self.polls if self.polls else 0.0


def disk_status(free_bytes: int) -> CheckStatus:
    """Whether the data folder has room left."""
    if free_bytes < DISK_FAIL_BYTES:
        return CheckStatus.FAIL
    return CheckStatus.WARN if free_bytes < DISK_WARN_BYTES else CheckStatus.OK


def format_bytes(count: int) -> str:
    """`1.5 GB`, `320 MB`, `12 KB`: for check summaries."""
    for unit, size in (("GB", 1024**3), ("MB", 1024**2), ("KB", 1024)):
        if count >= size:
            value = count / size
            return f"{value:.1f} {unit}" if value < 10 else f"{value:.0f} {unit}"  # noqa: PLR2004
    return f"{count} B"
