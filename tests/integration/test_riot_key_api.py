"""Riot key endpoints over a fake Riot API (no network)."""

from fastapi.testclient import TestClient

from tests.unit.application.test_catalog_service import FakeSource
from tests.unit.application.test_riot_gateway import FakeRiot, make
from tests.unit.application.test_secret_store import RIOT_KEY
from wardlight.adapters.inbound.api.app import ApiDependencies, create_api
from wardlight.adapters.inbound.api.security import SecurityPolicy
from wardlight.application.bus import EventBus
from wardlight.application.catalog import CatalogService
from wardlight.application.health import GetHealth
from wardlight.application.secrets import SecretStore
from wardlight.domain.errors import AuthError
from wardlight.domain.lifecycle import GamePhase

ORIGIN = "http://127.0.0.1:8765"


def client_for(key: str | None = RIOT_KEY) -> tuple[TestClient, FakeRiot]:
    gateway, riot, _ = make(key=key)
    deps = ApiDependencies(
        get_health=GetHealth(version="1.0.0", runtime="native"),
        secrets=SecretStore([], on_secret_seen=lambda _: None),
        bus=EventBus(),
        current_phase=lambda: GamePhase.IDLE,
        catalog=CatalogService(FakeSource([], [])),
        riot=gateway,
    )
    policy = SecurityPolicy(
        allowed_hosts=frozenset({"127.0.0.1"}), allowed_origins=frozenset({ORIGIN})
    )
    api = create_api(deps, version="1.0.0", policy=policy)
    return TestClient(api, base_url=ORIGIN, headers={"Origin": ORIGIN}), riot


def test_the_key_starts_unchecked_and_a_check_proves_it() -> None:
    client, _ = client_for()
    assert client.get("/api/riot/key").json() == {
        "state": "unchecked",
        "checked_at": None,
        "detail": None,
    }
    checked = client.post("/api/riot/key/check").json()
    assert checked["state"] == "valid"
    assert checked["checked_at"].startswith("2026-12-06")


def test_a_refused_key_is_reported_without_the_key() -> None:
    client, riot = client_for()
    riot.error = AuthError("Riot API", "HTTP 403: the key is invalid, expired or revoked")
    response = client.post("/api/riot/key/check")
    assert response.json()["state"] == "rejected"
    assert RIOT_KEY not in response.text
    assert client.get("/api/riot/key").json()["state"] == "rejected"


def test_a_missing_key_needs_no_check() -> None:
    client, riot = client_for(key=None)
    assert client.post("/api/riot/key/check").json()["state"] == "missing"
    assert riot.platforms == []


def test_checks_from_other_sites_are_refused() -> None:
    client, riot = client_for()
    response = client.post("/api/riot/key/check", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert riot.platforms == []
