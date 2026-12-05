"""Port for secret backends (docs/ARCHITECTURE.md §9, docs/SECURITY_MODEL.md)."""

from typing import Protocol

from wardlight.domain.secrets import SecretName, SecretSource


class SecretBackend(Protocol):
    """One place secrets can live. Read-only backends ignore `set` and `delete` requests."""

    @property
    def source(self) -> SecretSource:
        """Which source this backend is."""
        ...

    @property
    def writable(self) -> bool:
        """Whether the app may store and delete values here."""
        ...

    def get(self, name: SecretName) -> str | None:
        """The stored value, or None. Raises `SecretStoreUnavailableError` if it cannot be read."""
        ...

    def set(self, name: SecretName, value: str) -> None:
        """Store a value (writable backends only)."""
        ...

    def delete(self, name: SecretName) -> None:
        """Remove a value if present (writable backends only)."""
        ...
