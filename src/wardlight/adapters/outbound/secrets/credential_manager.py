"""Windows Credential Manager (or the platform keyring) via `keyring`: the desktop app's store."""

import keyring
import keyring.errors
from keyring.backend import KeyringBackend

from wardlight.domain.secrets import SecretName, SecretSource, SecretStoreUnavailableError

SERVICE = "io.github.thales-lobo.wardlight"


class CredentialManagerSecrets:
    """One credential per secret under the app's service name. Survives reinstalls."""

    source = SecretSource.CREDENTIAL_MANAGER
    writable = True

    def __init__(self, backend: KeyringBackend | None = None, service: str = SERVICE) -> None:
        self._backend = backend
        self._service = service

    def get(self, name: SecretName) -> str | None:
        """Stored value, or None."""
        try:
            return self._keyring().get_password(self._service, name.value) or None
        except keyring.errors.KeyringError as exc:
            raise SecretStoreUnavailableError(f"credential store unavailable: {exc}") from exc

    def set(self, name: SecretName, value: str) -> None:
        """Store or replace a value."""
        try:
            self._keyring().set_password(self._service, name.value, value)
        except keyring.errors.KeyringError as exc:
            raise SecretStoreUnavailableError(f"credential store unavailable: {exc}") from exc

    def delete(self, name: SecretName) -> None:
        """Remove a value; missing values are fine."""
        try:
            self._keyring().delete_password(self._service, name.value)
        except keyring.errors.PasswordDeleteError:
            return
        except keyring.errors.KeyringError as exc:
            raise SecretStoreUnavailableError(f"credential store unavailable: {exc}") from exc

    def _keyring(self) -> KeyringBackend:
        return self._backend if self._backend is not None else keyring.get_keyring()
