"""Domain errors. Adapters translate external failures into these (docs/ARCHITECTURE.md §8)."""


class WardlightError(Exception):
    """Base class for errors raised by Wardlight code."""


class SourceUnavailableError(WardlightError):
    """An external source (game client, Riot API, model server) cannot be reached."""

    def __init__(self, source: str, reason: str) -> None:
        super().__init__(f"{source} unavailable: {reason}")
        self.source = source
        self.reason = reason
