from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from wardlight.config import Runtime, Settings


def make(**kwargs: object) -> Settings:
    return Settings(_env_file=None, **kwargs)  # type: ignore[arg-type]


def test_defaults_are_local_only(settings: Settings) -> None:
    assert settings.host == "127.0.0.1"
    assert settings.port == 8765
    assert settings.runtime is Runtime.NATIVE
    assert settings.api_token is None
    assert not settings.lan_access
    assert not settings.metrics_enabled


def test_reads_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WARDLIGHT_PORT", "9000")
    monkeypatch.setenv("WARDLIGHT_RUNTIME", "docker")
    monkeypatch.setenv("WARDLIGHT_ALLOWED_HOSTS", '["127.0.0.1", "wardlight.lan"]')
    loaded = make()
    assert loaded.port == 9000
    assert loaded.runtime is Runtime.DOCKER
    assert loaded.allowed_hosts == ["127.0.0.1", "wardlight.lan"]


def test_empty_values_count_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WARDLIGHT_API_TOKEN", "")
    monkeypatch.setenv("WARDLIGHT_ALLOWED_HOSTS", "")
    loaded = make()
    assert loaded.api_token is None
    assert loaded.allowed_hosts == ["127.0.0.1", "localhost", "::1"]


def test_lan_access_requires_a_token() -> None:
    with pytest.raises(ValidationError, match="requires WARDLIGHT_API_TOKEN"):
        make(lan_access=True)
    assert make(lan_access=True, api_token=SecretStr("x" * 40)).lan_access


def test_log_dir_is_inside_data_dir(settings: Settings) -> None:
    assert settings.log_dir == settings.data_dir / "logs"


def test_browser_origins_follow_port_or_override() -> None:
    assert make(port=9100).browser_origins() == ["http://127.0.0.1:9100", "http://localhost:9100"]
    assert make(public_origins=["http://box:1"]).browser_origins() == ["http://box:1"]


def test_web_dist_used_only_when_built(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    assert make(web_dist=dist).resolved_web_dist() is None
    (dist / "index.html").write_text("<!doctype html>", encoding="utf-8")
    assert make(web_dist=dist).resolved_web_dist() == dist
