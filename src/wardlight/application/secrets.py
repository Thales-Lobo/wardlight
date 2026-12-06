"""Secret store: reads in precedence order, writes to the one writable backend.

Every value it reads or writes is handed to `on_secret_seen` (the log redactor in the composition
root), so a secret cannot appear in logs even when it has no recognisable shape.
"""

import hashlib
from collections.abc import Callable, Sequence

from wardlight.application.ports.secrets import SecretBackend
from wardlight.domain.secrets import (
    SecretName,
    SecretStatus,
    SecretStoreUnavailableError,
    mask,
    validate_secret,
)


class SecretStore:
    """All secret backends, highest precedence first."""

    def __init__(
        self, backends: Sequence[SecretBackend], on_secret_seen: Callable[[str], None]
    ) -> None:
        writable = [backend for backend in backends if backend.writable]
        if len(writable) > 1:
            raise ValueError("at most one writable secret backend")
        self._backends = tuple(backends)
        self._writable = writable[0] if writable else None
        self._on_secret_seen = on_secret_seen

    def get(self, name: SecretName) -> str | None:
        """The effective value: the first backend that has one."""
        for backend in self._backends:
            value = backend.get(name)
            if value:
                self._on_secret_seen(value)
                return value
        return None

    def fingerprint(self, name: SecretName) -> str | None:
        """A short digest of the effective value, to tell when it changed (never shown)."""
        value = self.get(name)
        return None if value is None else hashlib.sha256(value.encode()).hexdigest()[:16]

    def status(self, name: SecretName) -> SecretStatus:
        """Masked status of one secret, for the UI."""
        for backend in self._backends:
            value = backend.get(name)
            if value:
                self._on_secret_seen(value)
                return SecretStatus(
                    name,
                    configured=True,
                    source=backend.source,
                    masked=mask(value),
                    editable=backend is self._writable,
                )
        return SecretStatus(
            name, configured=False, source=None, masked=None, editable=self._writable is not None
        )

    def statuses(self) -> list[SecretStatus]:
        """Masked status of every known secret."""
        return [self.status(name) for name in SecretName]

    def set(self, name: SecretName, value: str) -> SecretStatus:
        """Validate and store a value; returns the effective status (an override may still win)."""
        cleaned = validate_secret(name, value)
        self._on_secret_seen(cleaned)
        self._require_writable().set(name, cleaned)
        return self.status(name)

    def delete(self, name: SecretName) -> SecretStatus:
        """Remove the stored value; a read-only source may still provide one."""
        self._require_writable().delete(name)
        return self.status(name)

    def _require_writable(self) -> SecretBackend:
        if self._writable is None:
            raise SecretStoreUnavailableError("no writable secret store in this runtime")
        return self._writable
