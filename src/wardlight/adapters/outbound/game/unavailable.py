"""Stand-ins that report "not running" until the LCU (#14) and Live Client (#13) adapters exist."""


class NoClient:
    """No League client: the watcher stays IDLE."""

    async def gameflow_phase(self) -> str | None:
        """Always unreachable."""
        return None


class NoLiveGame:
    """No running game."""

    async def game_time(self) -> float | None:
        """Never answers."""
        return None
