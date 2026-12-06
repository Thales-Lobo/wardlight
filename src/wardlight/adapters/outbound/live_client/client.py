"""Read-only Live Client Data API client: one `GET` of `allgamedata` per poll (docs/SPEC.md §5.1).

The API exists only while a game runs and has no authentication. Only `GET` requests, and only to
`ALLOWED_PATHS`. TLS trusts only Riot's CA; the host-name check stays on for `127.0.0.1` (the name
on the game's certificate) and is relaxed only for other hosts, such as `host.docker.internal`.
Calls are local and polled once per second by the watcher, which is their rate limit and their
retry: no game, a game that is loading and a game that just closed all read as "no game".
While recording, the raw payloads go to the sample sink, and the game's own OpenAPI spec is
captured once per game (the contract tests check the models against it).
"""

import ssl
from pathlib import Path
from typing import Final

import httpx2

from wardlight.adapters.outbound.game.tls import certificate_rejection, riot_tls_context
from wardlight.adapters.outbound.live_client.models import SOURCE, to_snapshot
from wardlight.application.ports.recording import SampleSink
from wardlight.domain.errors import InvalidPayloadError, SourceUnavailableError, WardlightError
from wardlight.domain.live_game import LiveSnapshot
from wardlight.domain.recording import LIVE_ALL_GAME_DATA, LIVE_SPEC, SampleSource

ALL_GAME_DATA: Final = "/liveclientdata/allgamedata"
OPENAPI_SPEC: Final = "/swagger/v3/openapi.json"
ALLOWED_PATHS: Final = frozenset({ALL_GAME_DATA, OPENAPI_SPEC})
TIMEOUT: Final = httpx2.Timeout(2.0, connect=0.5)
CERTIFICATE_HOST: Final = "127.0.0.1"
_NOT_FOUND = 404


def tls_context_for(base_url: str, ca_path: Path) -> ssl.SSLContext:
    """Riot's CA only; the host name is checked only when it is the one the certificate carries."""
    host = httpx2.URL(base_url).host
    return riot_tls_context(ca_path, check_hostname=host == CERTIFICATE_HOST)


class LiveClient:
    """The running game, read through the Live Client Data API."""

    def __init__(
        self,
        base_url: str,
        *,
        ca_path: Path,
        transport: httpx2.AsyncBaseTransport | None = None,
        sink: SampleSink | None = None,
    ) -> None:
        self._sink = sink
        self._spec_due = True
        self._http = httpx2.AsyncClient(
            base_url=base_url,
            verify=tls_context_for(base_url, ca_path),
            transport=transport,
            timeout=TIMEOUT,
            headers={"Accept": "application/json"},
            follow_redirects=False,
            trust_env=False,  # the game is local: never through a proxy
        )

    async def snapshot(self) -> LiveSnapshot | None:
        """The game as the player sees it, or None when no game answers (or it is still loading)."""
        sink = self._sink if self._sink is not None and self._sink.active else None
        try:
            payload = await self._get(ALL_GAME_DATA)
        except WardlightError as exc:
            self._spec_due = True
            if sink is not None:
                sink.record(SampleSource.LIVE_CLIENT, LIVE_ALL_GAME_DATA, None, type(exc).__name__)
            raise
        if sink is not None:
            error = None if payload is not None else "no game"
            sink.record(SampleSource.LIVE_CLIENT, LIVE_ALL_GAME_DATA, payload, error)
        if payload is None:
            self._spec_due = True
            return None
        if sink is not None and self._spec_due:
            self._spec_due = False
            await self._record_spec(sink)
        return to_snapshot(payload)

    async def aclose(self) -> None:
        """Close the connection pool."""
        await self._http.aclose()

    async def _record_spec(self, sink: SampleSink) -> None:
        """The game's OpenAPI spec, once per game: a failure only leaves it out of the recording."""
        try:
            spec = await self._get(OPENAPI_SPEC)
        except WardlightError as exc:
            sink.record(SampleSource.LIVE_CLIENT, LIVE_SPEC, None, type(exc).__name__)
            return
        sink.record(SampleSource.LIVE_CLIENT, LIVE_SPEC, spec, None if spec else "no spec")

    async def _get(self, path: str) -> object | None:
        if path not in ALLOWED_PATHS:
            raise ValueError(f"Live Client path not allowed: {path}")
        try:
            response = await self._http.get(path)
        except httpx2.ConnectTimeout:
            return None  # nothing listening (WSL's mirrored networking drops instead of refusing)
        except httpx2.ConnectError as exc:
            if reason := certificate_rejection(exc):
                raise SourceUnavailableError(SOURCE, reason) from None
            return None  # no game running
        except httpx2.TimeoutException:
            raise SourceUnavailableError(SOURCE, "no answer in time") from None
        except httpx2.HTTPError as exc:
            raise SourceUnavailableError(SOURCE, type(exc).__name__) from None
        if response.status_code == _NOT_FOUND:
            return None  # the game is loading: the data is not there yet
        if not response.is_success:
            raise SourceUnavailableError(SOURCE, f"HTTP {response.status_code}")
        try:
            payload: object = response.json()
        except ValueError:
            raise InvalidPayloadError(SOURCE, "invalid JSON") from None
        return payload
