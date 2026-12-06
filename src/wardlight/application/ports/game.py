"""Ports for the game sources the watcher polls (adapters: LCU #14, Live Client #13)."""

from typing import Protocol

from wardlight.domain.champ_select import ChampSelect


class LeagueClientSource(Protocol):
    """The League client (LCU): its gameflow phase and the champion select session."""

    async def gameflow_phase(self) -> str | None:
        """Phase name (`ChampSelect`, `InProgress`…), or None when the client is unreachable."""
        ...

    async def champ_select(self) -> ChampSelect | None:
        """The session without other players' identities; None outside champion select."""
        ...


class LiveGameSource(Protocol):
    """The running game's clock (Live Client Data API)."""

    async def game_time(self) -> float | None:
        """Game time in seconds, or None when no game answers."""
        ...
