"""Ports for the game sources the watcher polls (adapters: LCU #14, Live Client #13)."""

from typing import Protocol


class ClientPhaseSource(Protocol):
    """The League client's gameflow phase (LCU)."""

    async def gameflow_phase(self) -> str | None:
        """Phase name (`ChampSelect`, `InProgress`…), or None when the client is unreachable."""
        ...


class LiveGameSource(Protocol):
    """The running game's clock (Live Client Data API)."""

    async def game_time(self) -> float | None:
        """Game time in seconds, or None when no game answers."""
        ...
