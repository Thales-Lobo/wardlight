"""Secrets the app holds, where they come from and how they are shown (docs/SECURITY_MODEL.md).

Values never leave the secret store except to the adapter that needs them: the API shows only a
masked status, logs redact them, and LLM context builders never receive them.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

from wardlight.domain.errors import WardlightError

MASK = "••••"
_VISIBLE_TAIL = 4
_MIN_LENGTH_FOR_TAIL = 16


class SecretName(StrEnum):
    """Secrets the app knows. The value is the storage key and the `WARDLIGHT_*` variable suffix."""

    RIOT_API_KEY = "riot_api_key"
    ANTHROPIC_API_KEY = "anthropic_api_key"
    OPENAI_API_KEY = "openai_api_key"

    @property
    def env_var(self) -> str:
        """Environment variable that provides it (`WARDLIGHT_RIOT_API_KEY`)."""
        return f"WARDLIGHT_{self.value.upper()}"


class SecretSource(StrEnum):
    """Where a secret value comes from, in order of precedence."""

    ENVIRONMENT = "environment"  # WARDLIGHT_<NAME> or WARDLIGHT_<NAME>_FILE
    DOCKER_SECRET = "docker_secret"  # noqa: S105 - a source name: /run/secrets/wardlight_<name>
    CREDENTIAL_MANAGER = "credential_manager"  # keyring (Windows Credential Manager)
    FILE = "file"  # 0600 JSON file in the data directory


@dataclass(frozen=True, slots=True)
class SecretStatus:
    """What the UI may know about a secret: never the value."""

    name: SecretName
    configured: bool
    source: SecretSource | None
    masked: str | None
    editable: bool


class InvalidSecretError(WardlightError):
    """A secret value has the wrong shape. The message never contains the value."""

    def __init__(self, name: SecretName, reason: str) -> None:
        super().__init__(f"{name.value}: {reason}")
        self.name = name
        self.reason = reason


class SecretStoreUnavailableError(WardlightError):
    """The writable secret backend cannot be used (e.g. no credential manager)."""


_FORMATS: dict[SecretName, tuple[re.Pattern[str], str]] = {
    SecretName.RIOT_API_KEY: (
        re.compile(r"RGAPI-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"),
        "expected RGAPI- followed by a UUID (copy it from developer.riotgames.com)",
    ),
    SecretName.ANTHROPIC_API_KEY: (
        re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
        "expected a key that starts with sk-ant-",
    ),
    SecretName.OPENAI_API_KEY: (
        re.compile(r"[A-Za-z0-9_\-.]{16,}"),
        "expected at least 16 letters, digits, dots, dashes or underscores",
    ),
}
_MAX_LENGTH = 512


def validate_secret(name: SecretName, value: str) -> str:
    """Return the trimmed value, or raise `InvalidSecretError` without echoing it."""
    cleaned = value.strip()
    if not cleaned:
        raise InvalidSecretError(name, "the value is empty")
    if len(cleaned) > _MAX_LENGTH:
        raise InvalidSecretError(name, f"the value is longer than {_MAX_LENGTH} characters")
    pattern, hint = _FORMATS[name]
    if not pattern.fullmatch(cleaned):
        raise InvalidSecretError(name, hint)
    return cleaned


def mask(value: str) -> str:
    """Masked hint: the last 4 characters of long values only (`••••a1b2`), else just the mask."""
    if len(value) < _MIN_LENGTH_FOR_TAIL:
        return MASK
    return MASK + value[-_VISIBLE_TAIL:]
