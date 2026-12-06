"""Stand-in that reports "no game running" until the Live Client adapter (#13) exists."""


class NoLiveGame:
    """No running game."""

    async def game_time(self) -> float | None:
        """Never answers."""
        return None
