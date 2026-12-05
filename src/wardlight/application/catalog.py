"""Current static game data: the latest Data Dragon version, cached, usable offline."""

import asyncio
import time
from collections.abc import Callable

from wardlight.application.ports.catalog import CatalogSource
from wardlight.domain.catalog import Catalog, IconKind
from wardlight.domain.errors import NotFoundError, SourceUnavailableError

DEFAULT_LOCALE = "en_US"
VERSIONS_TTL_S = 6 * 3600.0
OFFLINE_RETRY_S = 300.0


class CatalogService:
    """The catalog every feature uses for names, icons and ID allow-lists."""

    def __init__(
        self,
        source: CatalogSource,
        *,
        locale: str = DEFAULT_LOCALE,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._source = source
        self._locale = locale
        self._clock = clock
        self._lock = asyncio.Lock()
        self._latest: str | None = None
        self._next_check = 0.0
        self._catalog: Catalog | None = None

    async def current(self) -> Catalog:
        """Catalog of the latest version (the newest cached one while offline)."""
        async with self._lock:
            version = await self._version()
            if self._catalog is None or self._catalog.version != version:
                self._catalog = await self._source.catalog(version, self._locale)
            return self._catalog

    async def icon(self, kind: IconKind, name: str) -> bytes:
        """Icon of an object of the current catalog; unknown names are refused, not fetched."""
        catalog = await self.current()
        if name not in _icon_names(catalog, kind):
            raise NotFoundError(f"no {kind.value} icon named {name!r} in {catalog.version}")
        return await self._source.icon(kind, catalog.version, name)

    async def _version(self) -> str:
        now = self._clock()
        if self._latest is not None and now < self._next_check:
            return self._latest
        try:
            published = await self._source.versions()
        except SourceUnavailableError:
            cached = self._source.cached_versions()
            if not cached:
                raise
            self._latest, self._next_check = cached[0], now + OFFLINE_RETRY_S
            return self._latest
        self._latest, self._next_check = published[0], now + VERSIONS_TTL_S
        return self._latest


def _icon_names(catalog: Catalog, kind: IconKind) -> set[str]:
    match kind:
        case IconKind.CHAMPION:
            return {champion.icon for champion in catalog.champions.values()}
        case IconKind.ITEM:
            return {item.icon for item in catalog.items.values()}
        case IconKind.SPELL:
            return {spell.icon for spell in catalog.spells.values()}
        case IconKind.RUNE:
            trees = {tree.icon for tree in catalog.rune_trees.values()}
            return trees | {rune.icon for rune in catalog.runes().values()}
