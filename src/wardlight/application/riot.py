"""The Riot API for the features, and what is known about the key it uses (docs/SPEC.md §5.3).

Every call through `RiotGateway` records whether Riot accepted the key. That knowledge belongs to
one key value, told apart by a fingerprint kept in memory: a key pasted in the UI starts unchecked,
and the "renew your key" prompt goes away as soon as a call with the new key succeeds.
"""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from wardlight.application.ports.riot import RiotApi
from wardlight.application.ports.storage import AccountRepository, JsonValue
from wardlight.application.secrets import SecretStore
from wardlight.domain.errors import AuthError, NotFoundError, WardlightError
from wardlight.domain.riot import Platform, RiotAccount, RiotId, RiotKeyState
from wardlight.domain.secrets import SecretName

FALLBACK_PLATFORM = Platform.NA1
"""Platform asked to check the key when no account is registered (any platform accepts it)."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class RiotKeyStatus:
    """The key's state, when Riot last answered about it, and why a check could not finish."""

    state: RiotKeyState
    checked_at: datetime | None = None
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class _Known:
    fingerprint: str
    status: RiotKeyStatus


class RiotGateway:
    """`RiotApi` calls that keep the key's state up to date."""

    def __init__(
        self,
        api: RiotApi,
        secrets: SecretStore,
        accounts: AccountRepository,
        *,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._api = api
        self._secrets = secrets
        self._accounts = accounts
        self._now = now
        self._known: _Known | None = None

    def key_status(self) -> RiotKeyStatus:
        """What is known about the key in use now (blocking: reads the secret store)."""
        return self._status_for(self._secrets.fingerprint(SecretName.RIOT_API_KEY))

    async def check_key(self) -> RiotKeyStatus:
        """Ask Riot whether the key works, on the active account's platform."""
        fingerprint = await self._fingerprint()
        if fingerprint is None:
            return RiotKeyStatus(RiotKeyState.MISSING)
        active = await self._accounts.active()
        platform = active.platform if active is not None else FALLBACK_PLATFORM
        try:
            await self._call(lambda: self._api.platform_status(platform))
        except AuthError:
            pass  # recorded by _call
        except WardlightError as exc:  # Riot unreachable or busy: the state is unchanged
            known = self._status_for(fingerprint)
            self._known = _Known(
                fingerprint, RiotKeyStatus(known.state, known.checked_at, str(exc))
            )
        return self._status_for(fingerprint)

    async def account(self, riot_id: RiotId, platform: Platform) -> RiotAccount:
        """The account behind a Riot ID."""
        return await self._call(lambda: self._api.account(riot_id, platform))

    async def match_ids(
        self, puuid: str, platform: Platform, *, start: int = 0, count: int = 20
    ) -> list[str]:
        """A page of the player's match ids, newest first."""
        return await self._call(
            lambda: self._api.match_ids(puuid, platform, start=start, count=count)
        )

    async def match(self, match_id: str) -> Mapping[str, JsonValue]:
        """A finished match, raw."""
        return await self._call(lambda: self._api.match(match_id))

    async def timeline(self, match_id: str) -> Mapping[str, JsonValue]:
        """A finished match's timeline, raw."""
        return await self._call(lambda: self._api.timeline(match_id))

    def _status_for(self, fingerprint: str | None) -> RiotKeyStatus:
        if fingerprint is None:
            return RiotKeyStatus(RiotKeyState.MISSING)
        if self._known is None or self._known.fingerprint != fingerprint:
            return RiotKeyStatus(RiotKeyState.UNCHECKED)
        return self._known.status

    async def _fingerprint(self) -> str | None:
        # The desktop's credential store blocks: keep it off the event loop.
        return await asyncio.to_thread(self._secrets.fingerprint, SecretName.RIOT_API_KEY)

    async def _call[T](self, call: Callable[[], Awaitable[T]]) -> T:
        fingerprint = await self._fingerprint()
        try:
            result = await call()
        except AuthError:
            self._record(fingerprint, RiotKeyState.REJECTED)
            raise
        except NotFoundError:
            self._record(fingerprint, RiotKeyState.VALID)  # Riot answered past the key check
            raise
        self._record(fingerprint, RiotKeyState.VALID)
        return result

    def _record(self, fingerprint: str | None, state: RiotKeyState) -> None:
        if fingerprint is not None:
            self._known = _Known(fingerprint, RiotKeyStatus(state, self._now()))
