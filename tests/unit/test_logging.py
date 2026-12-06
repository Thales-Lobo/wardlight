import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal

import pytest
import structlog

from wardlight.logging_config import (
    REDACTED,
    SecretRedactor,
    configure_logging,
    is_secret_key,
    redact_text,
)

FAKE_RIOT_KEY = "RGAPI-00000000-0000-0000-0000-000000000000"
FAKE_ANTHROPIC_KEY = "sk-ant-api03-abcdefghijklmnopqrstuv"
FAKE_OPENAI_KEY = "sk-proj-abcdefghijklmnopqrstuvwxyz0123"
SHAPELESS_TOKEN = (
    "shapeless-canary-for-redaction-tests"  # no recognisable shape: needs registration
)
CANARIES = (FAKE_RIOT_KEY, FAKE_ANTHROPIC_KEY, FAKE_OPENAI_KEY, SHAPELESS_TOKEN)


def redact(event: dict[str, Any], *known: str) -> dict[str, Any]:
    return dict(SecretRedactor(known)(None, "info", event))


@pytest.mark.parametrize(
    "key",
    [
        "api_token",
        "token",
        "password",
        "riot_api_key",
        "Authorization",
        "client_secret",
        "X-Riot-Token",
        "apikey",
        "key",
        "riot_key",
        "cookie",
        "credentials",
    ],
)
def test_secret_keys_are_redacted(key: str) -> None:
    assert is_secret_key(key)
    assert redact({key: "value"})[key] == REDACTED


@pytest.mark.parametrize(
    "key", ["input_tokens", "output_tokens", "token_count", "event", "monkey", "oauth_flow"]
)
def test_ordinary_keys_are_kept(key: str) -> None:
    assert not is_secret_key(key)
    assert redact({key: 42})[key] == 42


@pytest.mark.parametrize(
    ("text", "leak"),
    [
        (f"key={FAKE_RIOT_KEY}", "RGAPI-"),
        ("Authorization: Bearer abcdefghijklmnop", "abcdefghijklmnop"),
        ("Authorization: Basic cmlvdDpzM2NyZXRQYXNz", "cmlvdDpzM2NyZXRQYXNz"),
        (f"anthropic={FAKE_ANTHROPIC_KEY}", "sk-ant-"),
        (f"openai={FAKE_OPENAI_KEY}", "sk-proj-"),
        ("GET https://riot:s3cretPass@127.0.0.1:54321/lol", "s3cretPass"),
        ("GET https://x.test/a?region=euw&api_key=plainvalue1", "plainvalue1"),
        ("GET https://x.test/a?token=plainvalue2#frag", "plainvalue2"),
    ],
)
def test_secret_shapes_inside_text_are_redacted(text: str, leak: str) -> None:
    redacted = redact_text(text)
    assert leak not in redacted
    assert REDACTED in redacted


def test_ordinary_text_is_kept() -> None:
    text = "GET https://euw1.api.riotgames.com/lol/match?start=0&count=20 took 120 ms"
    assert redact_text(text) == text


def test_nested_values_are_redacted() -> None:
    event = {
        "event": "request",
        "headers": {"X-Riot-Token": FAKE_RIOT_KEY, "Accept": "application/json"},
        "params": [("region", "euw1"), ("q", f"Bearer {SHAPELESS_TOKEN}")],
        "deep": {"a": {"b": [{"note": f"uses {FAKE_ANTHROPIC_KEY}"}]}},
    }
    result = redact(event)
    assert result["headers"] == {"X-Riot-Token": REDACTED, "Accept": "application/json"}
    assert result["params"] == [["region", "euw1"], ["q", f"Bearer {REDACTED}"]]
    assert FAKE_ANTHROPIC_KEY not in json.dumps(result)


def test_registered_values_are_redacted_anywhere() -> None:
    result = redact(
        {"event": f"token is {SHAPELESS_TOKEN}", "x": [SHAPELESS_TOKEN]}, SHAPELESS_TOKEN
    )
    assert SHAPELESS_TOKEN not in json.dumps(result)


def test_short_values_are_not_registered() -> None:
    redactor = SecretRedactor(["abc"])
    assert redactor.text("abc abc") == "abc abc"


def test_objects_are_logged_as_redacted_repr() -> None:
    class Request:
        def __repr__(self) -> str:
            return f"<Request https://x.test/?api_key={FAKE_RIOT_KEY}>"

    assert FAKE_RIOT_KEY not in str(redact({"request": Request()})["request"])


def test_nesting_is_bounded() -> None:
    value: dict[str, Any] = {"leaf": "x"}
    for _ in range(20):
        value = {"n": value}
    assert REDACTED in json.dumps(redact({"deep": value}))


@pytest.fixture
def log_file(tmp_path: Path) -> Iterator[Path]:
    yield tmp_path / "wardlight.log"
    for handler in list(logging.getLogger().handlers):
        logging.getLogger().removeHandler(handler)
        handler.close()
    structlog.reset_defaults()


def configure(log_file: Path, fmt: Literal["console", "json"] = "json") -> None:
    configure_logging(
        level="INFO", fmt=fmt, log_dir=log_file.parent, redactor=SecretRedactor([SHAPELESS_TOKEN])
    )


def written(log_file: Path) -> str:
    for handler in logging.getLogger().handlers:
        handler.flush()
    return log_file.read_text("utf-8")


def test_configure_logging_writes_redacted_json(log_file: Path) -> None:
    configure(log_file)
    structlog.get_logger("test").info("using key", riot_api_key=FAKE_RIOT_KEY)
    line = written(log_file).strip().splitlines()[-1]
    record = json.loads(line)
    assert record["event"] == "using key"
    assert record["riot_api_key"] == REDACTED
    assert FAKE_RIOT_KEY not in line


def fail_with_secrets() -> None:
    raise RuntimeError(f"GET https://x.test/?api_key={FAKE_RIOT_KEY} token {SHAPELESS_TOKEN}")


def test_exceptions_are_rendered_and_redacted(log_file: Path) -> None:
    configure(log_file)
    try:
        fail_with_secrets()
    except RuntimeError:
        structlog.get_logger("test").exception("request failed")
    record = json.loads(written(log_file).strip().splitlines()[-1])
    assert "RuntimeError" in record["exception"]
    assert "Traceback" in record["exception"]
    assert not any(canary in json.dumps(record) for canary in CANARIES)


def test_stdlib_records_and_their_exceptions_are_redacted(log_file: Path) -> None:
    configure(log_file)
    stdlib = logging.getLogger("httpx")
    stdlib.info("HTTP Request: GET %s", f"https://x.test/?api_key={FAKE_RIOT_KEY}")
    stdlib.error("failed", exc_info=RuntimeError(f"{FAKE_ANTHROPIC_KEY} {FAKE_OPENAI_KEY}"))
    text = written(log_file)
    assert len(text.strip().splitlines()) == 2
    assert not any(canary in text for canary in CANARIES)


def test_console_format_is_redacted(log_file: Path, capsys: pytest.CaptureFixture[str]) -> None:
    configure(log_file, fmt="console")
    structlog.get_logger("test").info(
        "using", headers={"Authorization": f"Bearer {SHAPELESS_TOKEN}"}
    )
    written(log_file)
    assert SHAPELESS_TOKEN not in capsys.readouterr().err


@pytest.mark.parametrize(
    ("level", "expected"), [("INFO", logging.WARNING), ("DEBUG", logging.DEBUG)]
)
def test_per_request_http_logs_show_only_at_debug(
    log_file: Path, level: str, expected: int
) -> None:
    """The game sources are polled every second: one line per request would flood the logs."""
    configure_logging(level=level, fmt="json", log_dir=log_file.parent, redactor=SecretRedactor([]))
    assert logging.getLogger("httpx2").level == expected
