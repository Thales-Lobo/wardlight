"""System page endpoints and the optional Prometheus endpoint over fakes."""

from fastapi.testclient import TestClient

from tests.integration.api_deps import dependencies
from wardlight.adapters.inbound.api.app import create_api
from wardlight.adapters.inbound.api.security import SecurityPolicy

ORIGIN = "http://127.0.0.1:8765"
TOKEN = "t" * 40


def client_for(*, metrics: bool = False, token: str | None = None) -> TestClient:
    policy = SecurityPolicy(
        allowed_hosts=frozenset({"127.0.0.1"}), allowed_origins=frozenset({ORIGIN}), token=token
    )
    api = create_api(dependencies(), version="1.0.0", policy=policy, metrics=metrics)
    return TestClient(api, base_url=ORIGIN, headers={"Origin": ORIGIN})


def test_checks_probe_and_runtime() -> None:
    client = client_for()
    checks = client.post("/api/system/checks").json()
    assert [check["id"] for check in checks] == [
        "league_client",
        "live_client",
        "riot_key",
        "data_dragon",
        "ollama",
        "anthropic_key",
        "disk",
    ]
    assert {"id", "title", "status", "summary", "fix"} == set(checks[0])
    routes = client.post("/api/system/probe").json()
    assert routes[0] == {
        "source": "Live Client",
        "host": "127.0.0.1",
        "port": 2999,
        "result": "connects",
        "configured": True,
    }
    runtime = client.get("/api/system/runtime").json()
    assert runtime["rss_bytes"] == 120 * 1024**2
    assert runtime["sources"] == []


def test_checks_are_not_run_for_other_sites() -> None:
    response = client_for().post("/api/system/checks", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403


def test_metrics_are_off_by_default_and_token_protected_when_on() -> None:
    assert client_for().get("/metrics").status_code == 404
    open_metrics = client_for(metrics=True).get("/metrics")
    assert open_metrics.status_code == 200
    assert open_metrics.headers["content-type"].startswith("text/plain")
    values = dict(
        line.rsplit(" ", 1) for line in open_metrics.text.splitlines() if not line.startswith("#")
    )
    assert float(values["wardlight_process_resident_memory_bytes"]) == 120 * 1024**2
    assert float(values["wardlight_database_bytes"]) == 4096
    protected = client_for(metrics=True, token=TOKEN)
    assert protected.get("/metrics").status_code == 401
    authorized = protected.get("/metrics", headers={"Authorization": f"Bearer {TOKEN}"})
    assert authorized.status_code == 200
