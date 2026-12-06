"""Port for the Riot API (adapter: `adapters/outbound/riot_api/`, docs/SPEC.md §5.3)."""

from collections.abc import Mapping
from typing import Protocol

from wardlight.application.ports.storage import JsonValue
from wardlight.domain.riot import Platform, RiotAccount, RiotId


class RiotApi(Protocol):
    """Riot's web API, rate-limited and retried by the adapter.

    Raises `AuthError` when the key is missing or refused, `NotFoundError` for what Riot does not
    have (yet), `RateLimitedError` when Riot asks for a long pause, and `SourceUnavailableError`.
    """

    async def account(self, riot_id: RiotId, platform: Platform) -> RiotAccount:
        """The account behind a Riot ID."""
        ...

    async def match_ids(
        self, puuid: str, platform: Platform, *, start: int = 0, count: int = 20
    ) -> list[str]:
        """A page of the player's match ids, newest first."""
        ...

    async def match(self, match_id: str) -> Mapping[str, JsonValue]:
        """A finished match, raw (match-v5)."""
        ...

    async def timeline(self, match_id: str) -> Mapping[str, JsonValue]:
        """A finished match's timeline, raw (match-v5)."""
        ...

    async def platform_status(self, platform: Platform) -> None:
        """A cheap authenticated call that succeeds when the key is accepted."""
        ...
