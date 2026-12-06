from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from wardlight.config import DEV_SERVER_ORIGINS, Runtime, Settings, default_lcu_lockfile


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
    served = ["http://127.0.0.1:9100", "http://localhost:9100"]
    assert make(port=9100, runtime=Runtime.DOCKER).browser_origins() == served
    assert make(port=9100).browser_origins() == [*served, *DEV_SERVER_ORIGINS]
    assert make(public_origins=["http://box:1"]).browser_origins() == ["http://box:1"]


def test_web_dist_used_only_when_built(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    assert make(web_dist=dist).resolved_web_dist() is None
    (dist / "index.html").write_text("<!doctype html>", encoding="utf-8")
    assert make(web_dist=dist).resolved_web_dist() == dist


def test_short_api_token_is_refused_without_echoing_it() -> None:
    with pytest.raises(ValidationError) as error:
        make(api_token=SecretStr("short-token-value"))
    assert "at least 32 characters" in str(error.value)
    assert "short-token-value" not in str(error.value)


@pytest.mark.parametrize(
    "origin", ["*", "http://box:1/", "box:1", "javascript:alert(1)", "http://a b"]
)
def test_public_origins_must_be_origins(origin: str) -> None:
    with pytest.raises(ValidationError):
        make(public_origins=[origin])


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("win32", "C:/Riot Games/League of Legends/lockfile"),
        ("darwin", "/Applications/League of Legends.app/Contents/LoL/lockfile"),
        ("linux", "/mnt/c/Riot Games/League of Legends/lockfile"),
    ],
)
def test_lcu_lockfile_defaults_to_the_install_folder(
    monkeypatch: pytest.MonkeyPatch, platform: str, expected: str
) -> None:
    monkeypatch.setattr("sys.platform", platform)
    assert default_lcu_lockfile() == Path(expected)


def test_lcu_location_is_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WARDLIGHT_LCU_LOCKFILE", "/lol/lockfile")
    monkeypatch.setenv("WARDLIGHT_LCU_HOST", "host.docker.internal")
    settings = Settings(_env_file=None)
    assert settings.lcu_lockfile == Path("/lol/lockfile")
    assert settings.lcu_host == "host.docker.internal"
    with pytest.raises(ValidationError):
        Settings(_env_file=None, lcu_host="evil.example/path?")


def test_live_client_url_and_poll_interval_are_configurable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert Settings(_env_file=None).live_client_url == "https://127.0.0.1:2999"
    monkeypatch.setenv("WARDLIGHT_LIVE_CLIENT_URL", "https://host.docker.internal:2999")
    monkeypatch.setenv("WARDLIGHT_POLL_INTERVAL_S", "0.5")
    settings = Settings(_env_file=None)
    assert settings.live_client_url == "https://host.docker.internal:2999"
    assert settings.poll_interval_s == 0.5


@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1:2999", "https://127.0.0.1:2999/path", "https://user@127.0.0.1", "file:///x"],
)
def test_live_client_url_must_be_a_bare_https_origin(url: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, live_client_url=url)
