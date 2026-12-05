"""`0600` JSON file in the data directory: the store for Docker and native (development) runs."""

import json
import os
from pathlib import Path

from wardlight.domain.secrets import SecretName, SecretSource, SecretStoreUnavailableError

SECRETS_FILE = "secrets.json"
_FILE_MODE = 0o600
_DIR_MODE = 0o700


class FileSecrets:
    """Secrets in one JSON object, written atomically and readable only by the owner."""

    source = SecretSource.FILE
    writable = True

    def __init__(self, path: Path) -> None:
        self._path = path

    def get(self, name: SecretName) -> str | None:
        """Stored value, or None."""
        return self._read().get(name.value) or None

    def set(self, name: SecretName, value: str) -> None:
        """Store or replace a value."""
        data = self._read()
        data[name.value] = value
        self._write(data)

    def delete(self, name: SecretName) -> None:
        """Remove a value; missing values are fine."""
        data = self._read()
        if data.pop(name.value, None) is not None:
            self._write(data)

    def _read(self) -> dict[str, str]:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            raise SecretStoreUnavailableError(f"{SECRETS_FILE} cannot be read") from exc
        if not isinstance(raw, dict) or not all(isinstance(v, str) for v in raw.values()):
            raise SecretStoreUnavailableError(f"{SECRETS_FILE} is not a JSON object of strings")
        return {str(key): value for key, value in raw.items()}

    def _write(self, data: dict[str, str]) -> None:
        try:
            self._path.parent.mkdir(mode=_DIR_MODE, parents=True, exist_ok=True)
            temporary = self._path.with_suffix(".tmp")
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, _FILE_MODE)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, sort_keys=True)
            os.chmod(temporary, _FILE_MODE)  # umask-independent
            os.replace(temporary, self._path)
        except OSError as exc:
            raise SecretStoreUnavailableError(f"{SECRETS_FILE} cannot be written") from exc
