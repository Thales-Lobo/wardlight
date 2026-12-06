"""Riot API client: account-v1, match-v5 and lol-status-v4 (docs/SPEC.md §5.3, ARCHITECTURE §8).

The key is read from the secret store for every request, so a key pasted in the UI is used at
once, and it travels only in the `X-Riot-Token` header (never in a URL, a log or an error). Every
request waits for the rate limiter of its routing value. Timeouts, connection failures and `5xx`
answers are retried with exponential backoff and jitter; a `429` pauses the limit Riot names and is
retried when the pause is short. `401`/`403` mean the key is missing, expired or revoked.
Errors name the endpoint, never the Riot ID or PUUID asked for.
"""

from collections.abc import Awaitable, Callable, Mapping
from typing import Final
from urllib.parse import quote

import httpx2
from tenacity import AsyncRetrying, RetryCallState, retry_if_exception_type, stop_after_attempt
from tenacity.wait import wait_base, wait_exponential_jitter

from wardlight.adapters.outbound.riot_api.models import (
    SOURCE,
    check_status,
    to_account,
    to_match,
    to_match_ids,
)
from wardlight.adapters.outbound.riot_api.rate_limit import RateLimits
from wardlight.application.ports.storage import JsonValue
from wardlight.domain.errors import (
    AuthError,
    InvalidPayloadError,
    NotFoundError,
    RateLimitedError,
    SourceUnavailableError,
    WardlightError,
)
from wardlight.domain.riot import (
    Platform,
    RiotAccount,
    RiotId,
    account_region,
    check_puuid,
    match_platform,
    match_region,
)

BASE_URL: Final = "https://{routing}.api.riotgames.com"
TIMEOUT: Final = httpx2.Timeout(10.0, connect=5.0)
MAX_ATTEMPTS: Final = 3
MAX_INLINE_PAUSE_S: Final = 10.0
"""Longer `Retry-After` pauses are not waited for inline: the caller gets `RateLimitedError`."""
MAX_IDS_PER_PAGE: Final = 100
_TRANSIENT_STATUS = frozenset({500, 502, 503, 504})
_AUTH_STATUS = frozenset({401, 403})
_NOT_FOUND = 404
_TOO_MANY = 429


class _Retry(Exception):  # noqa: N818 - a control-flow signal, not an error
    """Try again; `final` is raised if no attempt is left. `backoff` is false after a `429`."""

    def __init__(self, final: WardlightError, *, backoff: bool) -> None:
        super().__init__(str(final))
        self.final = final
        self.backoff = backoff


class RiotApiClient:
    """`RiotApi` over Riot's HTTPS endpoints."""

    def __init__(
        self,
        http: httpx2.AsyncClient,
        key: Callable[[], Awaitable[str | None]],
        *,
        limits: RateLimits | None = None,
        retry_wait: wait_base | None = None,
        base_url: str = BASE_URL,
    ) -> None:
        self._http = http
        self._key = key
        self._limits = limits or RateLimits()
        self._backoff = retry_wait or wait_exponential_jitter(initial=1.0, max=8.0)
        self._base_url = base_url

    async def account(self, riot_id: RiotId, platform: Platform) -> RiotAccount:
        """The account behind a Riot ID (its PUUID and the Riot ID as Riot spells it)."""
        name, tag = quote(riot_id.game_name, safe=""), quote(riot_id.tag_line, safe="")
        path = f"/riot/account/v1/accounts/by-riot-id/{name}/{tag}"
        return to_account(await self._get(account_region(platform), "account-by-riot-id", path))

    async def match_ids(
        self, puuid: str, platform: Platform, *, start: int = 0, count: int = 20
    ) -> list[str]:
        """A page of the player's match ids, newest first."""
        if start < 0 or not 1 <= count <= MAX_IDS_PER_PAGE:
            raise ValueError("start must be >= 0 and count between 1 and 100")
        path = f"/lol/match/v5/matches/by-puuid/{check_puuid(puuid)}/ids"
        params = {"start": str(start), "count": str(count)}
        payload = await self._get(match_region(platform), "match-ids-by-puuid", path, params)
        return to_match_ids(payload)

    async def match(self, match_id: str) -> Mapping[str, JsonValue]:
        """A finished match, raw. `NotFoundError` while Riot has not published it yet."""
        region = match_region(match_platform(match_id))
        payload = await self._get(region, "match", f"/lol/match/v5/matches/{match_id}")
        return to_match(payload, match_id, "match")

    async def timeline(self, match_id: str) -> Mapping[str, JsonValue]:
        """A finished match's timeline (per-minute frames and events), raw."""
        region = match_region(match_platform(match_id))
        path = f"/lol/match/v5/matches/{match_id}/timeline"
        return to_match(await self._get(region, "timeline", path), match_id, "timeline")

    async def platform_status(self, platform: Platform) -> None:
        """A cheap authenticated call: succeeds when the key is accepted."""
        path = "/lol/status/v4/platform-data"
        check_status(await self._get(platform.value, "platform-status", path))

    async def _get(
        self, routing: str, method: str, path: str, params: Mapping[str, str] | None = None
    ) -> object:
        key = await self._key()
        if not key:
            raise AuthError(SOURCE, "no Riot API key is set")
        retrying = AsyncRetrying(
            stop=stop_after_attempt(MAX_ATTEMPTS),
            wait=self._wait,
            retry=retry_if_exception_type(_Retry),
            reraise=True,
        )
        try:
            async for attempt in retrying:
                with attempt:
                    return await self._get_once(routing, method, path, params, key)
        except _Retry as exc:
            raise exc.final from None
        raise SourceUnavailableError(SOURCE, "no attempt made")  # pragma: no cover

    def _wait(self, state: RetryCallState) -> float:
        error = state.outcome.exception() if state.outcome else None
        if isinstance(error, _Retry) and not error.backoff:
            return 0.0  # the rate limiter holds the request until Riot's pause is over
        return self._backoff(state)

    async def _get_once(
        self, routing: str, method: str, path: str, params: Mapping[str, str] | None, key: str
    ) -> object:
        await self._limits.acquire(routing, method)
        url = self._base_url.format(routing=routing) + path
        try:
            response = await self._http.get(
                url, params=params, headers={"X-Riot-Token": key}, timeout=TIMEOUT
            )
        except httpx2.TimeoutException:
            failure = SourceUnavailableError(SOURCE, f"{method}: no answer in time")
            raise _Retry(failure, backoff=True) from None
        except httpx2.TransportError as exc:
            failure = SourceUnavailableError(SOURCE, f"{method}: {type(exc).__name__}")
            raise _Retry(failure, backoff=True) from None
        self._limits.update(routing, method, response.headers)
        return self._payload(routing, method, response)

    def _payload(self, routing: str, method: str, response: httpx2.Response) -> object:
        status = response.status_code
        if status == _TOO_MANY:
            pause = _retry_after(response.headers.get("Retry-After"))
            self._limits.pause(routing, method, pause, response.headers.get("X-Rate-Limit-Type"))
            limited = RateLimitedError(SOURCE, pause)
            if pause > MAX_INLINE_PAUSE_S:
                raise limited
            raise _Retry(limited, backoff=False)
        if status in _AUTH_STATUS:
            raise AuthError(SOURCE, f"HTTP {status}: the key is invalid, expired or revoked")
        if status == _NOT_FOUND:
            raise NotFoundError(f"{SOURCE} has no {method} for that request yet")
        if status in _TRANSIENT_STATUS:
            raise _Retry(SourceUnavailableError(SOURCE, f"{method}: HTTP {status}"), backoff=True)
        if not response.is_success:
            raise SourceUnavailableError(SOURCE, f"{method}: HTTP {status}")
        try:
            payload: object = response.json()
        except ValueError:
            raise InvalidPayloadError(SOURCE, f"{method}: invalid JSON") from None
        return payload


def _retry_after(header: str | None) -> float:
    """Seconds Riot asked to wait (1 s when it did not say, at most an hour)."""
    try:
        seconds = float(header) if header else 1.0
    except ValueError:
        seconds = 1.0
    return min(max(seconds, 0.0), 3600.0)
