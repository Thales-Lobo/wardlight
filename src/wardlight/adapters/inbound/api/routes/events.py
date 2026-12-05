"""`GET /api/events`: server-sent events of the game lifecycle (docs/SECURITY_MODEL.md, B6).

The UI reads it with `fetch` streaming so the `Authorization` header is sent (no `EventSource`, no
token in the URL). Each client may hold a few streams; heartbeats keep proxies open and a send
timeout closes streams to clients that stopped reading. Events carry no secrets.
"""

import json
from collections import Counter
from collections.abc import AsyncIterator, Callable

from fastapi import APIRouter, HTTPException, Request
from sse_starlette import EventSourceResponse, ServerSentEvent

from wardlight.application.bus import EventBus, Subscription
from wardlight.application.events import PhaseChanged
from wardlight.domain.lifecycle import GamePhase

MAX_STREAMS_PER_CLIENT = 4
PING_S = 15
SEND_TIMEOUT_S = 30
_TOO_MANY = 429


class StreamLimiter:
    """Counts open event streams per client."""

    def __init__(self, max_per_client: int = MAX_STREAMS_PER_CLIENT) -> None:
        self._max = max_per_client
        self._open: Counter[str] = Counter()

    def acquire(self, client: str) -> bool:
        """Reserve a stream for this client, if it has fewer than the maximum."""
        if self._open[client] >= self._max:
            return False
        self._open[client] += 1
        return True

    def release(self, client: str) -> None:
        """Give a stream back."""
        self._open[client] -= 1
        if self._open[client] <= 0:
            del self._open[client]


def phase_event(phase: GamePhase, previous: GamePhase | None = None, at: str | None = None) -> str:
    """JSON payload of a `phase` event."""
    return json.dumps({"phase": phase.value, "previous": previous and previous.value, "at": at})


async def lifecycle_events(
    subscription: Subscription, current_phase: Callable[[], GamePhase]
) -> AsyncIterator[ServerSentEvent]:
    """The current phase first, then every change."""
    yield ServerSentEvent(event="phase", data=phase_event(current_phase()))
    async for event in subscription:
        if isinstance(event, PhaseChanged):
            data = phase_event(event.current, event.previous, event.at.isoformat())
            yield ServerSentEvent(event="phase", data=data)


def build_router(
    bus: EventBus, current_phase: Callable[[], GamePhase], limiter: StreamLimiter
) -> APIRouter:
    """Router for the event stream."""
    router = APIRouter(tags=["events"])

    @router.get(
        "/events",
        operation_id="streamEvents",
        response_class=EventSourceResponse,
        responses={200: {"content": {"text/event-stream": {}}, "description": "Lifecycle events"}},
    )
    async def events(request: Request) -> EventSourceResponse:
        client = request.client.host if request.client else "unknown"
        if not limiter.acquire(client):
            raise HTTPException(_TOO_MANY, "Too many event streams")

        async def stream() -> AsyncIterator[ServerSentEvent]:
            with bus.stream(PhaseChanged) as subscription:
                try:
                    async for item in lifecycle_events(subscription, current_phase):
                        yield item
                finally:
                    limiter.release(client)

        return EventSourceResponse(stream(), ping=PING_S, send_timeout=SEND_TIMEOUT_S)

    return router
