"""Read-only secret sources set by whoever runs the app: environment and Docker secrets."""

from collections.abc import Mapping
from pathlib import Path

from wardlight.domain.secrets import SecretName, SecretSource, SecretStoreUnavailableError

DOCKER_SECRETS_DIR = Path("/run/secrets")


def _read_file(path: Path, what: str) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError as exc:
        raise SecretStoreUnavailableError(f"{what} cannot be read: {exc.strerror}") from exc


class _ReadOnly:
    writable = False

    def set(self, name: SecretName, value: str) -> None:
        """Refuse: this source is managed outside the app."""
        raise SecretStoreUnavailableError(f"{name.value} comes from a read-only source")

    def delete(self, name: SecretName) -> None:
        """Refuse: this source is managed outside the app."""
        raise SecretStoreUnavailableError(f"{name.value} comes from a read-only source")


class EnvironmentSecrets(_ReadOnly):
    """`WARDLIGHT_<NAME>`, or the file named by `WARDLIGHT_<NAME>_FILE`. Highest precedence."""

    source = SecretSource.ENVIRONMENT

    def __init__(self, environ: Mapping[str, str]) -> None:
        self._environ = environ

    def get(self, name: SecretName) -> str | None:
        """Value from the variable, else from the file it points to."""
        value = self._environ.get(name.env_var, "").strip()
        if value:
            return value
        file_name = self._environ.get(f"{name.env_var}_FILE", "").strip()
        return _read_file(Path(file_name), f"{name.env_var}_FILE") if file_name else None


class DockerSecrets(_ReadOnly):
    """Docker or Compose secrets: `/run/secrets/wardlight_<name>`."""

    source = SecretSource.DOCKER_SECRET

    def __init__(self, directory: Path = DOCKER_SECRETS_DIR) -> None:
        self._directory = directory

    def get(self, name: SecretName) -> str | None:
        """Value of the secret file, if mounted."""
        path = self._directory / f"wardlight_{name.value}"
        return _read_file(path, f"Docker secret wardlight_{name.value}") if path.is_file() else None
