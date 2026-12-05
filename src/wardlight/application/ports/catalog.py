"""Port for the static game data source (Data Dragon, with its on-disk cache)."""

from typing import Protocol

from wardlight.domain.catalog import Catalog, IconKind


class CatalogSource(Protocol):
    """Data Dragon versions, datasets and icons."""

    async def versions(self) -> list[str]:
        """Published versions, newest first. Raises `SourceUnavailableError` when offline."""
        ...

    def cached_versions(self) -> list[str]:
        """Versions already on disk, newest first (for offline use)."""
        ...

    async def catalog(self, version: str, locale: str) -> Catalog:
        """Champions, items, runes and summoner spells of one version and locale."""
        ...

    async def icon(self, kind: IconKind, version: str, name: str) -> bytes:
        """PNG bytes of one icon."""
        ...
