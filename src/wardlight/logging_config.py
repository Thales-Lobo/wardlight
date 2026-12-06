"""Structured logging: structlog over stdlib logging, console or JSON, rotating file, redaction."""

import logging
import logging.handlers
import re
import sys
from collections.abc import Iterable, Mapping, MutableMapping
from pathlib import Path
from typing import Any, Literal

import structlog
from structlog.typing import Processor

REDACTED = "[redacted]"
_PROCESSOR_META = frozenset({"_record", "_from_structlog"})
_SECRET_KEY = re.compile(
    r"(^|_)(token|password|passwd|secret|api_?key|key|authorization|auth|cookie|credentials?)$"
)
_TEXT_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"RGAPI-[0-9a-fA-F-]{36}"), REDACTED),  # Riot API key
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"), REDACTED),  # Anthropic sk-ant-…, OpenAI sk-…
    (re.compile(r"(?i:\b(bearer|basic))\s+[A-Za-z0-9._~+/=-]{8,}"), rf"\1 {REDACTED}"),
    (re.compile(r"(://)[^/\s:@]+:[^/\s@]+@"), rf"\1{REDACTED}@"),  # user:password@host
    (
        re.compile(r"(?i)([?&](?:api_?key|key|token|access_token|password|secret)=)[^&#\s]+"),
        rf"\1{REDACTED}",
    ),
)
_MIN_KNOWN_LENGTH = 8
_MAX_DEPTH = 8
_MAX_BYTES = 5 * 1024 * 1024
_BACKUPS = 5
_PER_REQUEST_LOGGERS = ("httpx2",)
"""Loggers that write one line per HTTP request: shown only at DEBUG."""


def redact_text(text: str) -> str:
    """Replace key-shaped strings: Riot and LLM keys, auth headers, URL passwords, secret params."""
    for pattern, replacement in _TEXT_RULES:
        text = pattern.sub(replacement, text)
    return text


def is_secret_key(name: object) -> bool:
    """Whether a log field name looks like it holds a secret (`api_key`, `X-Riot-Token`, …)."""
    return bool(_SECRET_KEY.search(str(name).lower().replace("-", "_")))


class SecretRedactor:
    """Structlog processor that hides secrets in every log event (docs/SECURITY_MODEL.md).

    It redacts the values of secret-named fields, key-shaped strings, and every exact value
    registered with `add` (secrets without a recognisable shape, such as the API token), walking
    nested dicts, lists and tuples. Other objects are logged as their redacted `repr`.
    """

    def __init__(self, known: Iterable[str] = ()) -> None:
        self._known: set[str] = set()
        for value in known:
            self.add(value)

    def add(self, value: str) -> None:
        """Hide this exact value wherever it appears (values under 8 characters are ignored)."""
        if len(value) >= _MIN_KNOWN_LENGTH:
            self._known.add(value)

    def text(self, text: str) -> str:
        """Redact registered values, then key-shaped strings."""
        for value in sorted(self._known, key=len, reverse=True):
            text = text.replace(value, REDACTED)
        return redact_text(text)

    def __call__(
        self, _logger: object, _method: str, event_dict: MutableMapping[str, Any]
    ) -> MutableMapping[str, Any]:
        """Structlog processor entry point."""
        for key, value in list(event_dict.items()):
            if key not in _PROCESSOR_META:
                event_dict[key] = self._field(key, value, 0)
        return event_dict

    def _field(self, key: object, value: object, depth: int) -> object:
        if is_secret_key(key) and value is not None and not isinstance(value, (bool, int, float)):
            return REDACTED
        return self._value(value, depth)

    def _value(self, value: object, depth: int) -> object:
        if value is None or isinstance(value, (bool, int, float)):
            return value
        if isinstance(value, str):
            return self.text(value)
        if depth >= _MAX_DEPTH:
            return REDACTED
        if isinstance(value, Mapping):
            return {str(k): self._field(k, v, depth + 1) for k, v in value.items()}
        if isinstance(value, (list, tuple, set, frozenset)):
            return [self._value(item, depth + 1) for item in value]
        return self.text(repr(value))


def configure_logging(
    *,
    level: str,
    fmt: Literal["console", "json"],
    log_dir: Path | None,
    redactor: SecretRedactor,
) -> None:
    """Configure structlog and the root logger. Console goes to stderr; files are JSON.

    Exceptions are rendered to text before redaction, so secrets in messages and tracebacks are
    hidden too.
    """
    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.format_exc_info,
        redactor,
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
    for name in _PER_REQUEST_LOGGERS:  # the game sources are polled every second
        logging.getLogger(name).setLevel(level if level == "DEBUG" else "WARNING")


def _formatter(renderer: Processor, shared: list[Processor]) -> logging.Formatter:
    return structlog.stdlib.ProcessorFormatter(
        processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, renderer],
        foreign_pre_chain=shared,
    )
