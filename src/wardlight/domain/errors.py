"""Domain errors. Adapters translate external failures into these (docs/ARCHITECTURE.md §8)."""


class WardlightError(Exception):
    """Base class for errors raised by Wardlight code."""


class SourceUnavailableError(WardlightError):
    """An external source (game client, Riot API, model server) cannot be reached."""

    def __init__(self, source: str, reason: str) -> None:
        super().__init__(f"{source} unavailable: {reason}")
        self.source = source
        self.reason = reason


class NotFoundError(WardlightError):
    """A requested record does not exist."""


class ConflictError(WardlightError):
    """The change conflicts with existing data (for example a duplicate account)."""


class InvalidPayloadError(WardlightError):
    """An external source answered with data that does not have the expected shape."""

    def __init__(self, source: str, reason: str) -> None:
        super().__init__(f"{source} sent an invalid payload: {reason}")
        self.source = source
        self.reason = reason


class AuthError(WardlightError):
    """An external service refused the credentials, or none is configured (Riot 401/403)."""

    def __init__(self, source: str, reason: str) -> None:
        super().__init__(f"{source} refused the key: {reason}")
        self.source = source
        self.reason = reason


class RateLimitedError(WardlightError):
    """An external service asked to wait before the next request."""

    def __init__(self, source: str, retry_after_s: float) -> None:
        super().__init__(f"{source} rate limit reached: retry in {retry_after_s:.0f} s")
        self.source = source
        self.retry_after_s = retry_after_s
