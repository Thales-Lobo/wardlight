"""Read-only LCU client: gameflow phase and champion select (docs/RIOT_POLICY.md rule 6).

Only `GET` requests, and only to `ALLOWED_PATHS`; there is no code path that writes to the client.
The lockfile is read on every poll, so a restarted client (new port and password) is picked up
without a restart of Wardlight; its password is registered with the log redactor and kept nowhere
else. TLS trusts only Riot's CA with the host-name check relaxed (the certificate's CN is
`rclient`). Calls are local and polled once per second by the watcher, which is their rate limit and
their retry: a failed poll is logged and the next one tries again.
"""

import asyncio
import re
from collections.abc import Callable
from pathlib import Path
from typing import Final

import httpx2

from wardlight.adapters.outbound.game.tls import certificate_rejected, riot_tls_context
from wardlight.adapters.outbound.lcu.lockfile import Lockfile, read_lockfile
from wardlight.adapters.outbound.lcu.models import to_champ_select
from wardlight.domain.champ_select import ChampSelect
from wardlight.domain.errors import InvalidPayloadError, SourceUnavailableError

GAMEFLOW_PHASE: Final = "/lol-gameflow/v1/gameflow-phase"
CHAMP_SELECT_SESSION: Final = "/lol-champ-select/v1/session"
ALLOWED_PATHS: Final = frozenset({GAMEFLOW_PHASE, CHAMP_SELECT_SESSION})
TIMEOUT: Final = httpx2.Timeout(2.0, connect=1.0)
_PHASE = re.compile(r"^[A-Za-z]{1,32}$")
_NOT_FOUND = 404


class LcuClient:
    """The League client, read through its local API."""

    def __init__(
        self,
        lockfile: Path,
        *,
        ca_path: Path,
        on_secret_seen: Callable[[str], None],
        host: str = "127.0.0.1",
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._lockfile = lockfile
        self._tls = riot_tls_context(ca_path, check_hostname=False)
        self._on_secret_seen = on_secret_seen
        self._host = host
        self._transport = transport
        self._http: httpx2.AsyncClient | None = None
        self._connected_to: Lockfile | None = None

    async def gameflow_phase(self) -> str | None:
        """Phase name (`Lobby`, `ChampSelect`, `InProgress`…), or None when the client is down."""
        payload = await self._get(GAMEFLOW_PHASE)
        if payload is None:
            return None
        if not isinstance(payload, str) or not _PHASE.match(payload):
            raise InvalidPayloadError("LCU", "the gameflow phase is not a phase name")
        return payload

    async def champ_select(self) -> ChampSelect | None:
        """The champion select session without identities, or None outside champion select."""
        payload = await self._get(CHAMP_SELECT_SESSION)
        return None if payload is None else to_champ_select(payload)

    async def aclose(self) -> None:
        """Close the connection pool."""
        if self._http is not None:
            await self._http.aclose()
        self._http = None
        self._connected_to = None

    async def _get(self, path: str) -> object | None:
        if path not in ALLOWED_PATHS:
            raise ValueError(f"LCU path not allowed: {path}")
        lockfile = await asyncio.to_thread(read_lockfile, self._lockfile)
        if lockfile is None:
            await self.aclose()
            return None
        self._on_secret_seen(lockfile.password)
        http = await self._client_for(lockfile)
        try:
            response = await http.get(path)
        except httpx2.ConnectError as exc:
            if certificate_rejected(exc):
                reason = "certificate not signed by Riot (riotgames.pem)"
                raise SourceUnavailableError("LCU", reason) from None
            return None  # stale lockfile: the client is closing or crashed
        except httpx2.TimeoutException:
            raise SourceUnavailableError("LCU", "no answer in time") from None
        except httpx2.HTTPError as exc:
            raise SourceUnavailableError("LCU", type(exc).__name__) from None
        return self._payload(response)

    @staticmethod
    def _payload(response: httpx2.Response) -> object | None:
        if response.status_code == _NOT_FOUND:
            return None
        if not response.is_success:
            raise SourceUnavailableError("LCU", f"HTTP {response.status_code}")
        try:
            payload: object = response.json()
        except ValueError:
            raise InvalidPayloadError("LCU", "invalid JSON") from None
        return payload

    async def _client_for(self, lockfile: Lockfile) -> httpx2.AsyncClient:
        if self._http is None or self._connected_to != lockfile:
            await self.aclose()
            self._http = httpx2.AsyncClient(
                base_url=f"https://{self._host}:{lockfile.port}",
                auth=httpx2.BasicAuth("riot", lockfile.password),
                verify=self._tls,
                transport=self._transport,
                timeout=TIMEOUT,
                headers={"Accept": "application/json"},
                follow_redirects=False,
                trust_env=False,  # never through a proxy: the credential stays on this machine
            )
            self._connected_to = lockfile
        return self._http
