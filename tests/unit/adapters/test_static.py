from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from wardlight.adapters.inbound.api.static import mount_web


def make_client(tmp_path: Path) -> TestClient:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>shell</title>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    app = FastAPI()

    @app.get("/api/known")
    def known() -> dict[str, bool]:
        return {"ok": True}

    mount_web(app, dist)
    return TestClient(app)


def test_serves_index_and_assets(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    index = client.get("/")
    assert "shell" in index.text
    assert index.headers["cache-control"] == "no-cache"
    assert client.get("/assets/app.js").text == "console.log(1)"


def test_client_routes_fall_back_to_index(tmp_path: Path) -> None:
    response = make_client(tmp_path).get("/post-game/last")
    assert response.status_code == 200
    assert "shell" in response.text


def test_api_paths_never_fall_back(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    assert client.get("/api/known").json() == {"ok": True}
    assert client.get("/api/unknown").status_code == 404
