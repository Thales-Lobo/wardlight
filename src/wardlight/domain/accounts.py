"""Riot accounts registered by the player (several can exist; one is active)."""

from dataclasses import dataclass, replace
from datetime import datetime

from wardlight.domain.riot import Platform, RiotId


@dataclass(frozen=True, slots=True)
class Account:
    """A Riot account on a platform. `puuid` is filled after the first account-v1 lookup."""

    riot_id: RiotId
    platform: Platform
    created_at: datetime
    active: bool = False
    puuid: str | None = None
    id: int | None = None

    def with_puuid(self, puuid: str) -> Account:
        """Copy with the PUUID resolved."""
        return replace(self, puuid=puuid)
