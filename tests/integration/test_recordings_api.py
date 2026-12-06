"""Recording and replay endpoints over the synthetic fixture (no game, no network)."""

import shutil
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import REPO_ROOT
from tests.integration.api_deps import dependencies
from tests.unit.application.test_recording_service import FakeRecordings
from wardlight.adapters.inbound.api.app import create_api
from wardlight.adapters.inbound.api.security import SecurityPolicy
from wardlight.application.ports.storage import RecordingInfo

ORIGIN = "http://127.0.0.1:8765"
SYNTHETIC = REPO_ROOT / "tests" / "fixtures" / "recordings" / "synthetic_game.jsonl.gz"
NAME = "wardlight-20261206-200000.jsonl.gz"
AT = datetime(2026, 12, 6, 20, tzinfo=UTC)


async def client_for(tmp_path: Path, *, content: bytes | None = None) -> TestClient:
    folder = tmp_path / "recordings"
    folder.mkdir()
    if content is None:
        shutil.copy(SYNTHETIC, folder / NAME)
    else:
        (folder / NAME).write_bytes(content)
    index = FakeRecordings()
    await index.add(RecordingInfo(NAME, AT, 95.0, (folder / NAME).stat().st_size, anonymized=True))
    policy = SecurityPolicy(
        allowed_hosts=frozenset({"127.0.0.1"}), allowed_origins=frozenset({ORIGIN})
    )
    api = create_api(dependencies(tmp_path, index), version="1.0.0", policy=policy)
    return TestClient(api, base_url=ORIGIN, headers={"Origin": ORIGIN})


async def test_recording_is_off_until_turned_on(tmp_path: Path) -> None:
    client = await client_for(tmp_path)
    assert client.get("/api/recorder").json() == {
        "enabled": False,
        "forced": False,
        "file_name": None,
        "since": None,
    }
    assert client.put("/api/recorder", json={"enabled": True}).json()["enabled"] is True


async def test_a_recording_is_replayed_and_stopped(tmp_path: Path) -> None:
    client = await client_for(tmp_path)
    (listed,) = client.get("/api/recordings").json()
    assert listed["file_name"] == NAME
    assert client.get("/api/replay").json()["active"] is False
    started = client.post("/api/replay", json={"file_name": NAME, "speed": "instant"}).json()
    assert started["active"] is True
    assert (started["file_name"], started["speed"], started["duration_s"]) == (
        NAME,
        "instant",
        95.0,
    )
    assert client.get("/api/replay").json()["active"] is True
    assert client.delete("/api/replay").json() == {
        "active": False,
        "file_name": None,
        "speed": None,
        "position_s": 0.0,
        "duration_s": 0.0,
        "finished": False,
    }


async def test_only_indexed_recordings_by_plain_name(tmp_path: Path) -> None:
    client = await client_for(tmp_path)
    missing = client.post("/api/replay", json={"file_name": "other.jsonl.gz"})
    assert missing.status_code == 404
    for name in ("../secrets.json", "a/b.jsonl.gz", "x.txt"):
        response = client.post("/api/replay", json={"file_name": name})
        assert response.status_code == 422, name
    assert client.post("/api/recordings/..%2Fx.jsonl.gz/anonymize").status_code in {404, 422}


async def test_an_unreadable_recording_says_why(tmp_path: Path) -> None:
    client = await client_for(tmp_path, content=b"not gzip")
    response = client.post("/api/replay", json={"file_name": NAME})
    assert response.status_code == 422
    assert response.json() == {"detail": "not a gzip file"}


async def test_recordings_are_anonymized_and_deleted(tmp_path: Path) -> None:
    client = await client_for(tmp_path)
    copy = client.post(f"/api/recordings/{NAME}/anonymize").json()
    assert copy["anonymized"] is True
    assert (tmp_path / "recordings" / copy["file_name"]).is_file()
    assert client.delete(f"/api/recordings/{NAME}").status_code == 204
    assert not (tmp_path / "recordings" / NAME).exists()
    assert [r["file_name"] for r in client.get("/api/recordings").json()] == [copy["file_name"]]
    assert client.delete(f"/api/recordings/{NAME}").status_code == 404


async def test_changes_from_other_sites_are_refused(tmp_path: Path) -> None:
    client = await client_for(tmp_path)
    evil = {"Origin": "https://evil.example"}
    assert client.put("/api/recorder", json={"enabled": True}, headers=evil).status_code == 403
    assert client.post("/api/replay", json={"file_name": NAME}, headers=evil).status_code == 403
