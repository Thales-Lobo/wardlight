import json
import logging
from pathlib import Path

import pytest
import structlog

from wardlight.logging_config import REDACTED, configure_logging, redact_secrets, redact_text

FAKE_RIOT_KEY = "RGAPI-00000000-0000-0000-0000-000000000000"


@pytest.mark.parametrize(
    "key", ["api_token", "token", "password", "riot_api_key", "Authorization", "client_secret"]
)
def test_secret_keys_are_redacted(key: str) -> None:
    assert redact_secrets(None, "info", {key: "value"})[key] == REDACTED


@pytest.mark.parametrize("key", ["input_tokens", "output_tokens", "token_count", "event"])
def test_ordinary_keys_are_kept(key: str) -> None:
    assert redact_secrets(None, "info", {key: 42})[key] == 42


def test_secret_values_inside_text_are_redacted() -> None:
    text = f"key={FAKE_RIOT_KEY} auth=Bearer abcdefghijklmnop anthropic=sk-ant-api03-abcdefghijkl"
    redacted = redact_text(text)
    assert "RGAPI-" not in redacted
    assert "abcdefghijklmnop" not in redacted
    assert "sk-ant-" not in redacted
    assert redacted.count(REDACTED) == 3


def test_configure_logging_writes_redacted_json(tmp_path: Path) -> None:
    try:
        configure_logging(level="INFO", fmt="json", log_dir=tmp_path)
        structlog.get_logger("test").info("using key", riot_api_key=FAKE_RIOT_KEY)
        for handler in logging.getLogger().handlers:
            handler.flush()
        line = (tmp_path / "wardlight.log").read_text("utf-8").strip().splitlines()[-1]
        record = json.loads(line)
        assert record["event"] == "using key"
        assert record["riot_api_key"] == REDACTED
        assert FAKE_RIOT_KEY not in line
    finally:
        for handler in list(logging.getLogger().handlers):
            logging.getLogger().removeHandler(handler)
            handler.close()
        structlog.reset_defaults()
