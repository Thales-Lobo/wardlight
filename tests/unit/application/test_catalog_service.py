import pytest

from wardlight.application.catalog import OFFLINE_RETRY_S, VERSIONS_TTL_S, CatalogService
from wardlight.domain.catalog import Catalog, Champion, IconKind
from wardlight.domain.errors import NotFoundError, SourceUnavailableError


def catalog_for(version: str) -> Catalog:
    return Catalog(
        version=version,
        locale="en_US",
        champions={103: Champion(103, "Ahri", "Ahri", "Ahri.png")},
        items={},
        rune_trees={},
        spells={},
    )


class FakeSource:
    def __init__(self, published: list[str], cached: list[str]) -> None:
        self.published = published
        self.cached = cached
        self.online = True
        self.version_calls = 0
        self.catalog_calls: list[str] = []
        self.icon_calls: list[tuple[IconKind, str, str]] = []

    async def versions(self) -> list[str]:
        self.version_calls += 1
        if not self.online:
            raise SourceUnavailableError("Data Dragon", "offline")
        return self.published

    def cached_versions(self) -> list[str]:
        return self.cached

    async def catalog(self, version: str, locale: str) -> Catalog:
        self.catalog_calls.append(version)
        return catalog_for(version)

    async def icon(self, kind: IconKind, version: str, name: str) -> bytes:
        self.icon_calls.append((kind, version, name))
        return b"png"


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


async def test_latest_version_is_used_and_checked_again_after_the_ttl() -> None:
    source, clock = FakeSource(["16.23.1", "16.22.1"], []), Clock()
    service = CatalogService(source, clock=clock)
    assert (await service.current()).version == "16.23.1"
    assert (await service.current()).version == "16.23.1"
    assert source.version_calls == 1
    assert source.catalog_calls == ["16.23.1"]
    source.published = ["16.24.1", "16.23.1"]
    clock.now += VERSIONS_TTL_S
    assert (await service.current()).version == "16.24.1"


async def test_offline_uses_the_newest_cached_version_and_retries_later() -> None:
    source, clock = FakeSource([], ["16.22.1", "16.21.1"]), Clock()
    source.online = False
    service = CatalogService(source, clock=clock)
    assert (await service.current()).version == "16.22.1"
    source.online, source.published = True, ["16.23.1"]
    clock.now += OFFLINE_RETRY_S
    assert (await service.current()).version == "16.23.1"


async def test_offline_without_cache_raises() -> None:
    source = FakeSource([], [])
    source.online = False
    with pytest.raises(SourceUnavailableError):
        await CatalogService(source).current()


async def test_only_icons_of_catalog_objects_are_fetched() -> None:
    source = FakeSource(["16.23.1"], [])
    service = CatalogService(source)
    assert await service.icon(IconKind.CHAMPION, "Ahri.png") == b"png"
    with pytest.raises(NotFoundError):
        await service.icon(IconKind.CHAMPION, "Unknown.png")
    with pytest.raises(NotFoundError):
        await service.icon(IconKind.ITEM, "Ahri.png")
    assert source.icon_calls == [(IconKind.CHAMPION, "16.23.1", "Ahri.png")]
