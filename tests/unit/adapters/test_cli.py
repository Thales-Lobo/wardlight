import io
import json
from pathlib import Path

import httpx2
import pytest
from pydantic import SecretStr
from typer.testing import CliRunner

from wardlight import __version__
from wardlight.adapters.inbound.cli import serve as serving
from wardlight.adapters.inbound.cli.app import build_cli
from wardlight.application.doctor import Diagnosis
from wardlight.bootstrap import build_application
from wardlight.config import Settings
from wardlight.domain.doctor import CheckResult, CheckStatus, RouteProbe, RouteResult

runner = CliRunner()


def cli_for(settings: Settings, transport: httpx2.BaseTransport | None = None):
    return build_cli(build_application, settings_factory=lambda: settings, http_transport=transport)


class Recorder:
    """MockTransport handler that records requests and answers with a fixed status."""

    def __init__(self, status: int = 200, error: Exception | None = None) -> None:
        self.status = status
        self.error = error
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return httpx2.Response(self.status, json={"status": "ok"})


def test_version(settings: Settings) -> None:
    result = runner.invoke(cli_for(settings), ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == __version__


def test_openapi_writes_schema(settings: Settings, tmp_path: Path) -> None:
    output = tmp_path / "nested" / "openapi.json"
    result = runner.invoke(cli_for(settings), ["openapi", str(output)])
    assert result.exit_code == 0
    schema = json.loads(output.read_text("utf-8"))
    assert schema["paths"]["/api/health"]["get"]["operationId"] == "getHealth"


def test_healthcheck_succeeds_on_200(settings: Settings) -> None:
    handler = Recorder(200)
    result = runner.invoke(cli_for(settings, httpx2.MockTransport(handler)), ["healthcheck"])
    assert result.exit_code == 0
    assert str(handler.requests[0].url) == "http://127.0.0.1:8765/api/health"
    assert "Authorization" not in handler.requests[0].headers


def test_healthcheck_sends_token_and_fails_on_error_status(settings: Settings) -> None:
    with_token = settings.model_copy(update={"api_token": SecretStr("s" * 40)})
    handler = Recorder(401)
    result = runner.invoke(cli_for(with_token, httpx2.MockTransport(handler)), ["healthcheck"])
    assert result.exit_code == 1
    assert handler.requests[0].headers["Authorization"] == "Bearer " + "s" * 40


def test_healthcheck_fails_when_unreachable(settings: Settings) -> None:
    handler = Recorder(error=httpx2.ConnectError("refused"))
    result = runner.invoke(cli_for(settings, httpx2.MockTransport(handler)), ["healthcheck"])
    assert result.exit_code == 1


def test_serve_rejects_short_stdin_token(settings: Settings) -> None:
    result = runner.invoke(cli_for(settings), ["serve", "--token-stdin"], input="short\n")
    assert result.exit_code != 0
    assert "token" in result.output.lower()


def test_read_token_accepts_long_tokens() -> None:
    assert serving.read_token(io.StringIO("a" * 43 + "\n")) == "a" * 43
    with pytest.raises(serving.TokenError):
        serving.read_token(io.StringIO(""))


def test_bind_socket_picks_free_port() -> None:
    sock = serving.bind_socket("127.0.0.1", 0)
    try:
        assert sock.getsockname()[1] > 0
    finally:
        sock.close()


def test_announce_writes_ready_line() -> None:
    stream = io.StringIO()
    serving.announce(43210, stream)
    line = stream.getvalue()
    assert line.startswith(serving.READY_PREFIX)
    assert json.loads(line.removeprefix(serving.READY_PREFIX)) == {"port": 43210}


SYNTHETIC = (
    Path(__file__).resolve().parents[2] / "fixtures" / "recordings" / "synthetic_game.jsonl.gz"
)


class FakeServer:
    def run(self, sockets: list[object]) -> None:
        for sock in sockets:
            sock.close()  # type: ignore[attr-defined]


def test_record_and_replay_run_the_server_in_their_mode(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[Settings] = []

    def factory(chosen: Settings):
        started.append(chosen)
        return build_application(chosen, {})

    monkeypatch.setattr(serving, "make_server", lambda api, on_ready: FakeServer())
    cli = build_cli(factory, settings_factory=lambda: settings)
    assert runner.invoke(cli, ["record", "--port", "0"]).exit_code == 0
    replayed = runner.invoke(cli, ["replay", str(SYNTHETIC), "--speed", "10x", "--port", "0"])
    assert replayed.exit_code == 0, replayed.output
    recording, replaying = started
    assert recording.record_games is True
    assert (replaying.replay_file, replaying.replay_speed) == (SYNTHETIC, "10x")
    missing = runner.invoke(cli, ["replay", "no-such-file.jsonl.gz"])
    assert missing.exit_code != 0


def test_anonymize_writes_a_copy(settings: Settings, tmp_path: Path) -> None:
    calls: list[tuple[Path, Path]] = []

    def anonymizer(source: Path, target: Path) -> int:
        calls.append((source, target))
        return 42

    cli = build_cli(build_application, settings_factory=lambda: settings, anonymizer=anonymizer)
    result = runner.invoke(cli, ["anonymize", str(SYNTHETIC), str(tmp_path / "copy.jsonl.gz")])
    assert result.exit_code == 0
    assert "42 bytes" in result.stdout
    assert calls == [(SYNTHETIC, tmp_path / "copy.jsonl.gz")]
    without = runner.invoke(cli_for(settings), ["anonymize", str(SYNTHETIC), str(tmp_path / "x")])
    assert without.exit_code != 0


def test_doctor_prints_each_check_with_its_fix_and_fails_on_a_failed_check(
    settings: Settings,
) -> None:
    class Handle:
        api = None

        def prepare_runtime(self) -> None:
            return None

        async def diagnose(self, *, probe: bool) -> Diagnosis:
            checks = [
                CheckResult("disk", "Disk space", CheckStatus.OK, "50 GB free."),
                CheckResult("riot_key", "Riot API key", CheckStatus.FAIL, "Refused.", "Renew it."),
            ]
            route = RouteProbe("LCU", "127.0.0.1", 54321, RouteResult.CONNECTS, configured=True)
            return Diagnosis(checks, [route] if probe else [])

    cli = build_cli(lambda _: Handle(), settings_factory=lambda: settings)  # type: ignore[arg-type,return-value]
    result = runner.invoke(cli, ["doctor", "--probe"])
    assert result.exit_code == 1
    assert result.stdout.splitlines() == [
        "[ ok ] Disk space: 50 GB free.",
        "[FAIL] Riot API key: Refused.",
        "       Renew it.",
        "Routes to the game:",
        "  LCU 127.0.0.1:54321: connects (configured)",
    ]


def test_doctor_runs_against_the_real_application_offline(
    settings: Settings, tmp_path: Path
) -> None:
    offline = settings.model_copy(
        update={"lcu_lockfile": tmp_path / "no-lockfile", "ollama_url": "http://127.0.0.1:9"}
    )
    result = runner.invoke(cli_for(offline), ["doctor"])
    assert "[info] League client: Not running" in result.stdout
    assert "Data Dragon" in result.stdout
    assert result.exit_code in {0, 1}
