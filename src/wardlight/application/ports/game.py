"""Ports for the game sources the watcher polls (adapters: LCU #14, Live Client #13)."""

from typing import Protocol

from wardlight.domain.champ_select import ChampSelect
from wardlight.domain.live_game import LiveSnapshot


class LeagueClientSource(Protocol):
    """The League client (LCU): its gameflow phase and the champion select session."""

    async def gameflow_phase(self) -> str | None:
        """Phase name (`ChampSelect`, `InProgress`…), or None when the client is unreachable."""
        ...

    async def champ_select(self) -> ChampSelect | None:
        """The session without other players' identities; None outside champion select."""
        ...


class LiveGameSource(Protocol):
    """The running game (Live Client Data API)."""

    async def snapshot(self) -> LiveSnapshot | None:
        """The game as the player sees it (players as slots), or None when no game answers."""
        ...
