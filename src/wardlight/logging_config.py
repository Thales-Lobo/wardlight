"""Structured logging: structlog over stdlib logging, console or JSON, rotating file, redaction."""

import logging
import logging.handlers
import re
import sys
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any, Literal

import structlog
from structlog.typing import Processor

REDACTED = "[redacted]"
_SECRET_KEY = re.compile(r"^(.*_)?(token|password|secret|api_key|authorization)$", re.IGNORECASE)
_SECRET_VALUE = re.compile(
    r"RGAPI-[0-9a-fA-F-]{36}|sk-ant-[A-Za-z0-9_\-]{8,}|(?i:bearer)\s+[A-Za-z0-9._~+/=-]{8,}"
)
_MAX_BYTES = 5 * 1024 * 1024
_BACKUPS = 5


def redact_secrets(
    _logger: object, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Structlog processor: hide values of secret-looking keys and key-shaped strings."""
    for key, value in list(event_dict.items()):
        if _SECRET_KEY.match(key):
            event_dict[key] = REDACTED
        elif isinstance(value, str):
            event_dict[key] = redact_text(value)
    return event_dict


def redact_text(text: str) -> str:
    """Replace Riot keys, Anthropic keys and bearer tokens inside a string."""
    return _SECRET_VALUE.sub(REDACTED, text)


def configure_logging(*, level: str, fmt: Literal["console", "json"], log_dir: Path | None) -> None:
    """Configure structlog and the root logger. Console goes to stderr; files are JSON."""
    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        redact_secrets,
    ]
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    renderer: Processor = (
        structlog.processors.JSONRenderer()
        if fmt == "json"
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(_formatter(renderer, shared))
    handlers: list[logging.Handler] = [console]
    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            log_dir / "wardlight.log", maxBytes=_MAX_BYTES, backupCount=_BACKUPS, encoding="utf-8"
        )
        file_handler.setFormatter(_formatter(structlog.processors.JSONRenderer(), shared))
        handlers.append(file_handler)
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()
    for handler in handlers:
        root.addHandler(handler)
    root.setLevel(level)


def _formatter(renderer: Processor, shared: list[Processor]) -> logging.Formatter:
    return structlog.stdlib.ProcessorFormatter(
        processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, renderer],
        foreign_pre_chain=shared,
    )
