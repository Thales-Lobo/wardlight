import json
import logging
import threading
import time
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

import httpx2
import pytest
import structlog
from fastapi.testclient import TestClient
from pydantic import SecretStr

from wardlight import __version__
from wardlight.adapters.inbound.cli import serve as serving
from wardlight.bootstrap import build_application
from wardlight.config import Runtime, Settings

TOKEN = "k" * 43


def client_for(settings: Settings) -> TestClient:
    return TestClient(build_application(settings).api, base_url="http://127.0.0.1:8765")


def test_health(settings: Settings) -> None:
    response = client_for(settings).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__, "runtime": "native"}


def test_desktop_mode_requires_token_and_allows_tauri_origin(settings: Settings) -> None:
    desktop = settings.model_copy(
        update={"runtime": Runtime.DESKTOP, "api_token": SecretStr(TOKEN)}
    )
    client = client_for(desktop)
    assert client.get("/api/health").status_code == 401
    response = client.get(
        "/api/health",
        headers={"Authorization": f"Bearer {TOKEN}", "Origin": "http://tauri.localhost"},
    )
    assert response.status_code == 200
    assert response.json()["runtime"] == "desktop"
    assert response.headers["access-control-allow-origin"] == "http://tauri.localhost"


def test_browser_mode_has_no_cors(settings: Settings) -> None:
    response = client_for(settings).get("/api/health", headers={"Origin": "http://tauri.localhost"})
    assert "access-control-allow-origin" not in response.headers


def test_serves_built_web_app(settings: Settings, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>Wardlight</title>", encoding="utf-8")
    client = client_for(settings.model_copy(update={"web_dist": dist}))
    assert "Wardlight" in client.get("/game").text
    assert client.get("/api/health").status_code == 200


def test_prepare_runtime_creates_data_and_log_dirs(settings: Settings) -> None:
    try:
        build_application(settings).prepare_runtime()
        assert settings.log_dir.is_dir()
    finally:
        for handler in list(logging.getLogger().handlers):
            logging.getLogger().removeHandler(handler)
            handler.close()
        structlog.reset_defaults()


@pytest.fixture
def running_server(settings: Settings) -> Iterator[tuple[int, serving.AnnouncingServer]]:
    sock = serving.bind_socket("127.0.0.1", 0)
    port = int(sock.getsockname()[1])
    ready = threading.Event()
    configured = settings.model_copy(update={"port": port, "api_token": SecretStr(TOKEN)})
    server = serving.make_server(build_application(configured).api, on_ready=ready.set)
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    assert ready.wait(10), "server did not become ready"
    yield port, server
    server.should_exit = True
    thread.join(10)
    sock.close()


def test_real_server_on_random_port_with_token(
    running_server: tuple[int, serving.AnnouncingServer],
) -> None:
    port, _ = running_server
    url = f"http://127.0.0.1:{port}/api/health"
    started = time.monotonic()
    assert httpx2.get(url, timeout=5).status_code == 401
    ok = httpx2.get(url, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=5)
    assert ok.status_code == 200
    assert time.monotonic() - started < 5


@pytest.mark.parametrize(
    "path", ["/api/health", "//api/health", "/API/health", "//api/openapi.json", "/api/health/"]
)
def test_token_bypass_attempts_fail(settings: Settings, path: str) -> None:
    desktop = settings.model_copy(
        update={"runtime": Runtime.DESKTOP, "api_token": SecretStr(TOKEN)}
    )
    response = client_for(desktop).get(f"http://127.0.0.1:8765{path}")  # absolute: raw path
    assert response.request.url.path == path
    assert response.status_code == 401
    assert "version" not in response.text


def test_cross_site_page_cannot_read_or_frame_the_api(settings: Settings) -> None:
    client = client_for(settings)
    evil = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    assert evil.headers["x-frame-options"] == "DENY"
    no_cors = client.get("/api/health", headers={"Sec-Fetch-Site": "cross-site"})
    assert no_cors.status_code == 403
    rebinding = client.get("/api/health", headers={"Host": "evil.example:8765"})
    assert rebinding.status_code == 400


def test_event_stream_sends_the_phase_and_caps_streams(
    running_server: tuple[int, serving.AnnouncingServer],
) -> None:
    port, _ = running_server
    url = f"http://127.0.0.1:{port}/api/events"
    auth = {"Authorization": f"Bearer {TOKEN}"}
    assert httpx2.get(url, timeout=5).status_code == 401
    with ExitStack() as stack:
        streams = [
            stack.enter_context(httpx2.stream("GET", url, headers=auth, timeout=5))
            for _ in range(4)
        ]
        first = streams[0]
        assert first.status_code == 200
        assert first.headers["content-type"].startswith("text/event-stream")
        assert first.headers["cache-control"] == "no-store"
        reader = first.iter_lines()  # keep a reference: closing the iterator closes the stream
        assert next(reader) == "event: phase"
        assert json.loads(next(reader).removeprefix("data:"))["phase"] == "idle"
        assert httpx2.get(url, headers=auth, timeout=5).status_code == 429
