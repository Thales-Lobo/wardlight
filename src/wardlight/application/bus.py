"""Typed in-process event bus (docs/ARCHITECTURE.md §5).

`publish` never blocks: each subscription has its own queue. Handler subscriptions run in their own
task, so a slow feature never delays the watcher, and a failing handler is logged, never propagated.
Handlers of snapshot events (`LiveTick`) and streams (SSE) have bounded queues and drop their oldest
event when they fall behind; handlers of other events never miss one.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress
from typing import cast

from wardlight.application.events import SNAPSHOT_EVENTS, Event

_log = logging.getLogger(__name__)
STREAM_QUEUE_SIZE = 64
SNAPSHOT_QUEUE_SIZE = 4

type Handler[E: Event] = Callable[[E], Awaitable[None]]


class Subscription:
    """A queue of events of the given types. Close it when done (or use it as a context manager)."""

    def __init__(
        self, bus: EventBus, types: tuple[type[Event], ...], *, maxsize: int, drop_oldest: bool
    ) -> None:
        self._bus = bus
        self.types = types
        self._queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=maxsize)
        self._drop_oldest = drop_oldest

    def offer(self, event: Event) -> None:
        """Queue an event without waiting (bounded streams drop their oldest event when full)."""
        if self._queue.full() and self._drop_oldest:
            self._queue.get_nowait()
        self._queue.put_nowait(event)

    def __aiter__(self) -> AsyncIterator[Event]:
        return self

    async def __anext__(self) -> Event:
        return await self._queue.get()

    def close(self) -> None:
        """Stop receiving events."""
        self._bus.unsubscribe(self)

    def __enter__(self) -> Subscription:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class EventBus:
    """Fan-out of events to subscriptions by exact event type."""

    def __init__(self) -> None:
        self._subscriptions: list[Subscription] = []
        self._handlers: list[tuple[Subscription, Handler[Event]]] = []
        self._tasks: list[asyncio.Task[None]] = []

    def subscribe[E: Event](self, event_type: type[E], handler: Handler[E]) -> None:
        """Run `handler` for every event of this type (in order, in its own task, from `start`).

        For snapshot events the handler may skip stale ones: it always gets the newest.
        """
        kind = cast("type[Event]", event_type)
        snapshots = kind in SNAPSHOT_EVENTS
        maxsize = SNAPSHOT_QUEUE_SIZE if snapshots else 0
        subscription = Subscription(self, (kind,), maxsize=maxsize, drop_oldest=snapshots)
        self._subscriptions.append(subscription)
        self._handlers.append((subscription, cast("Handler[Event]", handler)))

    def stream(self, *types: type[Event], maxsize: int = STREAM_QUEUE_SIZE) -> Subscription:
        """A bounded queue of these event types that drops its oldest event when full."""
        subscription = Subscription(self, types, maxsize=maxsize, drop_oldest=True)
        self._subscriptions.append(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription) -> None:
        """Remove a subscription (idempotent)."""
        with suppress(ValueError):
            self._subscriptions.remove(subscription)

    def publish(self, event: Event) -> None:
        """Deliver to every subscription of the event's type. Never blocks."""
        for subscription in list(self._subscriptions):
            if type(event) in subscription.types:
                subscription.offer(event)

    async def start(self) -> None:
        """Start one task per handler subscription."""
        for subscription, handler in self._handlers:
            name = getattr(handler, "__qualname__", repr(handler))
            self._tasks.append(asyncio.create_task(_consume(subscription, handler), name=name))

    async def stop(self) -> None:
        """Cancel the handler tasks."""
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with suppress(asyncio.CancelledError):
                await task
        self._tasks.clear()


async def _consume(subscription: Subscription, handler: Handler[Event]) -> None:
    async for event in subscription:
        try:
            await handler(event)
        except Exception:  # noqa: BLE001 - one failing subscriber must not stop the others (§5)
            name, kind = getattr(handler, "__qualname__", "?"), type(event).__name__
            _log.exception("event handler failed", extra={"handler": name, "event": kind})
