"""The secrets API never returns a stored value, not even in errors (docs/SECURITY_MODEL.md)."""

import json
import logging
from pathlib import Path

from fastapi.testclient import TestClient

from wardlight.adapters.outbound.secrets.file_store import SECRETS_FILE
from wardlight.bootstrap import build_application
from wardlight.config import Settings

CANARY = "RGAPI-00000000-0000-0000-0000-000000000000"
OPENAI_CANARY = "openai-canary-value-for-tests"


def client_for(settings: Settings, environ: dict[str, str] | None = None) -> TestClient:
    app = build_application(settings, environ or {})
    return TestClient(app.api, base_url="http://127.0.0.1:8765")


def test_store_list_and_delete_without_returning_values(settings: Settings) -> None:
    client = client_for(settings)
    stored = client.put("/api/secrets/riot_api_key", json={"value": CANARY})
    assert stored.status_code == 200
    assert stored.json() == {
        "name": "riot_api_key",
        "configured": True,
        "source": "file",
        "masked": "••••0000",
        "editable": True,
    }
    listed = client.get("/api/secrets")
    assert CANARY not in listed.text
    assert {item["name"] for item in listed.json()} == {
        "riot_api_key",
        "anthropic_api_key",
        "openai_api_key",
    }
    on_disk = json.loads((settings.data_dir / SECRETS_FILE).read_text())
    assert on_disk["riot_api_key"] == CANARY
    deleted = client.delete("/api/secrets/riot_api_key")
    assert deleted.json()["configured"] is False


def test_errors_never_echo_the_submitted_value(settings: Settings) -> None:
    client = client_for(settings)
    bodies: list[dict[str, object]] = [
        {"value": OPENAI_CANARY + "!"},  # wrong shape for an OpenAI key
        {"value": OPENAI_CANARY * 200},  # too long for the request model
        {"value": 12345, "extra": OPENAI_CANARY},  # wrong type
    ]
    for body in bodies:
        response = client.put("/api/secrets/openai_api_key", json=body)
        assert response.status_code == 422
        assert OPENAI_CANARY not in response.text
        assert "12345" not in response.text
    unknown = client.put("/api/secrets/not_a_secret", json={"value": OPENAI_CANARY})
    assert unknown.status_code == 422
    assert OPENAI_CANARY not in unknown.text


def test_environment_overrides_are_reported_as_read_only(settings: Settings) -> None:
    client = client_for(settings, {"WARDLIGHT_RIOT_API_KEY": CANARY})
    status = next(s for s in client.get("/api/secrets").json() if s["name"] == "riot_api_key")
    assert status["source"] == "environment"
    assert status["editable"] is False
    assert CANARY not in json.dumps(status)


def test_loaded_secrets_are_redacted_from_logs(settings: Settings, tmp_path: Path) -> None:
    app = build_application(settings.model_copy(update={"data_dir": tmp_path}), {})
    app.prepare_runtime()
    try:
        client = TestClient(app.api, base_url="http://127.0.0.1:8765")
        client.put("/api/secrets/openai_api_key", json={"value": OPENAI_CANARY})
        logging.getLogger("test").warning("leaked %s", OPENAI_CANARY)
        for handler in logging.getLogger().handlers:
            handler.flush()
        assert OPENAI_CANARY not in (tmp_path / "logs" / "wardlight.log").read_text()
    finally:
        for handler in list(logging.getLogger().handlers):
            logging.getLogger().removeHandler(handler)
            handler.close()
