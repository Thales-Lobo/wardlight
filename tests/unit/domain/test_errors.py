from wardlight.domain.errors import SourceUnavailableError, WardlightError


def test_source_unavailable_keeps_context() -> None:
    error = SourceUnavailableError("live_client", "connection refused")
    assert isinstance(error, WardlightError)
    assert error.source == "live_client"
    assert error.reason == "connection refused"
    assert str(error) == "live_client unavailable: connection refused"
