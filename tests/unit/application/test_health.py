from wardlight.application.health import GetHealth, HealthReport


def test_health_reports_version_and_runtime() -> None:
    assert GetHealth(version="1.2.3", runtime="desktop")() == HealthReport(
        status="ok", version="1.2.3", runtime="desktop"
    )
