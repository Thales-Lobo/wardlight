"""Catalog endpoints over a fake source (no network)."""

from fastapi.testclient import TestClient

from tests.unit.application.test_catalog_service import FakeSource
from tests.unit.application.test_riot_gateway import make as make_riot
from wardlight.adapters.inbound.api.app import ApiDependencies, create_api
from wardlight.adapters.inbound.api.security import SecurityPolicy
from wardlight.application.bus import EventBus
from wardlight.application.catalog import CatalogService
from wardlight.application.health import GetHealth
from wardlight.application.secrets import SecretStore
from wardlight.domain.catalog import Catalog, IconKind
from wardlight.domain.errors import InvalidPayloadError
from wardlight.domain.lifecycle import GamePhase

LOCAL = frozenset({"127.0.0.1"})


def client_for(source: FakeSource) -> TestClient:
    deps = ApiDependencies(
        get_health=GetHealth(version="1.0.0", runtime="native"),
        secrets=SecretStore([], on_secret_seen=lambda _: None),
        bus=EventBus(),
        current_phase=lambda: GamePhase.IDLE,
        catalog=CatalogService(source),
        riot=make_riot(key=None)[0],
    )
    policy = SecurityPolicy(allowed_hosts=LOCAL, allowed_origins=frozenset())
    return TestClient(create_api(deps, version="1.0.0", policy=policy), base_url="http://127.0.0.1")


def test_catalog_summary() -> None:
    response = client_for(FakeSource(["16.23.1"], [])).get("/api/catalog")
    assert response.status_code == 200
    assert response.json() == {
        "version": "16.23.1",
        "patch": "16.23",
        "locale": "en_US",
        "champions": 1,
        "items": 0,
        "runes": 0,
        "spells": 0,
    }


def test_icons_are_png_and_cached_privately() -> None:
    client = client_for(FakeSource(["16.23.1"], []))
    icon = client.get("/api/catalog/icons/champion/Ahri.png")
    assert icon.status_code == 200
    assert icon.headers["content-type"] == "image/png"
    assert icon.headers["cache-control"] == "private, max-age=604800, immutable"
    assert client.get("/api/catalog/icons/champion/Nobody.png").status_code == 404
    assert client.get("/api/catalog/icons/weapon/Ahri.png").status_code == 422


def test_unavailable_and_invalid_data() -> None:
    offline = FakeSource([], [])
    offline.online = False
    assert client_for(offline).get("/api/catalog").status_code == 503

    class Broken(FakeSource):
        async def catalog(self, version: str, locale: str) -> Catalog:
            raise InvalidPayloadError("Data Dragon", "bad")

        async def icon(self, kind: IconKind, version: str, name: str) -> bytes:
            raise InvalidPayloadError("Data Dragon", "bad")

    assert client_for(Broken(["16.23.1"], [])).get("/api/catalog").status_code == 502
