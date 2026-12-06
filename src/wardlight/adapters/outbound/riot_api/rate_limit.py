"""Client-side rate limiting for the Riot API (docs/ARCHITECTURE.md §8).

Riot limits each key per routing value ("application" limits, `X-App-Rate-Limit`) and per
endpoint ("method" limits, `X-Method-Rate-Limit`), as `requests:seconds` pairs. Each limit is kept
as a log of send times: a request waits until every window has room. A sliding log is stricter
than Riot's own windows, so a key that respects it never exceeds them. The limits Riot announces
replace the defaults with every response; a `429` pauses the limit it names for `Retry-After`
seconds. Requests for one routing value wait in one FIFO queue, so they go out in order.
"""

import asyncio
import bisect
import re
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Final

_PAIR = re.compile(r"^\s*(\d{1,7}):(\d{1,6})\s*$")
_MAX_WINDOWS = 8
MARGIN_S: Final = 0.1
"""Extra wait after a window frees up: Riot counts arrivals, we count departures."""


@dataclass(frozen=True, slots=True)
class Window:
    """At most `limit` requests in any `seconds`."""

    limit: int
    seconds: float


DEFAULT_APP_WINDOWS: Final = (Window(20, 1), Window(100, 120))
"""Development and personal key limits (docs/SPEC.md §5.3), until Riot's headers say otherwise."""


def parse_windows(header: str | None) -> tuple[Window, ...]:
    """`20:1,100:120` → two windows. Malformed pairs are ignored."""
    if not header:
        return ()
    windows = []
    for part in header.split(",")[:_MAX_WINDOWS]:
        found = _PAIR.match(part)
        if found and int(found.group(1)) > 0 and int(found.group(2)) > 0:
            windows.append(Window(int(found.group(1)), float(found.group(2))))
    return tuple(windows)


class SlidingLog:
    """Send times of one limit, and a pause set by a `429`."""

    def __init__(self, windows: tuple[Window, ...] = ()) -> None:
        self.windows = windows
        self._sent: list[float] = []
        self._paused_until = 0.0

    def delay(self, now: float) -> float:
        """Seconds to wait before the next request may be sent (0 if it may go now)."""
        wait = self._paused_until - now
        for window in self.windows:
            first_in_window = bisect.bisect_right(self._sent, now - window.seconds)
            if len(self._sent) - first_in_window >= window.limit:
                oldest_to_expire = self._sent[len(self._sent) - window.limit]
                wait = max(wait, oldest_to_expire + window.seconds + MARGIN_S - now)
        return max(wait, 0.0)

    def record(self, now: float) -> None:
        """Note a request sent at `now`, and forget those older than every window."""
        self._sent.append(now)
        longest = max((window.seconds for window in self.windows), default=0.0)
        del self._sent[: bisect.bisect_right(self._sent, now - longest - MARGIN_S)]

    def pause(self, until: float) -> None:
        """Send nothing before `until`."""
        self._paused_until = max(self._paused_until, until)


class RateLimits:
    """Application limits per routing value and method limits per (routing value, method)."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._clock = clock
        self._sleep = sleep
        self._apps: dict[str, SlidingLog] = {}
        self._methods: dict[tuple[str, str], SlidingLog] = {}
        self._queues: dict[str, asyncio.Lock] = {}

    async def acquire(self, routing: str, method: str) -> None:
        """Wait in this routing value's queue until both limits have room; count the request."""
        app, endpoint = self._logs(routing, method)
        async with self._queues.setdefault(routing, asyncio.Lock()):
            while True:
                now = self._clock()
                wait = max(app.delay(now), endpoint.delay(now))
                if wait <= 0:
                    break
                await self._sleep(wait)
            app.record(now)
            endpoint.record(now)

    def update(self, routing: str, method: str, headers: Mapping[str, str]) -> None:
        """Adopt the limits Riot announced in a response."""
        app, endpoint = self._logs(routing, method)
        if windows := parse_windows(headers.get("X-App-Rate-Limit")):
            app.windows = windows
        if windows := parse_windows(headers.get("X-Method-Rate-Limit")):
            endpoint.windows = windows

    def pause(self, routing: str, method: str, seconds: float, limit_type: str | None) -> None:
        """After a `429`: pause the limit Riot named (a busy service pauses only the endpoint)."""
        app, endpoint = self._logs(routing, method)
        until = self._clock() + seconds
        (app if limit_type == "application" else endpoint).pause(until)

    def _logs(self, routing: str, method: str) -> tuple[SlidingLog, SlidingLog]:
        app = self._apps.setdefault(routing, SlidingLog(DEFAULT_APP_WINDOWS))
        return app, self._methods.setdefault((routing, method), SlidingLog())
