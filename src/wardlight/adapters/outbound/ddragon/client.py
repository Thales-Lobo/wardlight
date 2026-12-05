"""Data Dragon adapter: HTTPS with retries, validated JSON, files cached per version on disk."""

import os
import re
from collections.abc import Callable
from pathlib import Path

import httpx2
from pydantic import TypeAdapter, ValidationError
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)
from tenacity.wait import wait_base

from wardlight.adapters.outbound.ddragon.models import (
    ChampionFile,
    ItemFile,
    RuneTreeData,
    SpellFile,
)
from wardlight.domain.catalog import (
    Catalog,
    Champion,
    IconKind,
    Item,
    Rune,
    RuneTree,
    SummonerSpell,
)
from wardlight.domain.errors import InvalidPayloadError, NotFoundError, SourceUnavailableError

BASE_URL = "https://ddragon.leagueoflegends.com"
SOURCE = "Data Dragon"
TIMEOUT = httpx2.Timeout(10.0, connect=5.0)
_VERSION = re.compile(r"\d+\.\d+\.\d+")
_LOCALE = re.compile(r"[a-z]{2}_[A-Z]{2}")
_ICON = re.compile(r"(?!.*\.\.)[A-Za-z0-9_][A-Za-z0-9_./-]{0,200}\.png")
_DATASETS = ("champion", "item", "runesReforged", "summoner")
_NOT_FOUND = 404
_TRANSIENT_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})
_VERSIONS = TypeAdapter(list[str])
_RUNES = TypeAdapter(list[RuneTreeData])


class _TransientError(Exception):
    """Retry me: a timeout, a connection error or a transient status."""


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


class DataDragon:
    """`CatalogSource` over the Data Dragon CDN with a per-version cache in `cache_dir`."""

    def __init__(
        self,
        http: httpx2.AsyncClient,
        cache_dir: Path,
        *,
        base_url: str = BASE_URL,
        retry_wait: wait_base | None = None,
    ) -> None:
        self._http = http
        self._cache = cache_dir
        self._base = base_url.rstrip("/")
        self._wait = retry_wait or wait_exponential_jitter(multiplier=0.5, max=4.0)

    async def versions(self) -> list[str]:
        """Published versions, newest first (only well-formed ones)."""
        raw = await self._get("/api/versions.json")
        versions = [
            v for v in _parse(_VERSIONS.validate_json, raw, "versions") if _VERSION.fullmatch(v)
        ]
        if not versions:
            raise InvalidPayloadError(SOURCE, "no versions")
        return sorted(versions, key=_version_key, reverse=True)

    def cached_versions(self) -> list[str]:
        """Versions with a cached dataset, newest first."""
        if not self._cache.is_dir():
            return []
        found = [p.name for p in self._cache.iterdir() if p.is_dir() and _VERSION.fullmatch(p.name)]
        return sorted(found, key=_version_key, reverse=True)

    async def catalog(self, version: str, locale: str) -> Catalog:
        """Load (or download once) the four datasets and build the catalog."""
        if not _VERSION.fullmatch(version) or not _LOCALE.fullmatch(locale):
            raise InvalidPayloadError(SOURCE, "bad version or locale")
        raw = {name: await self._dataset(version, locale, name) for name in _DATASETS}
        champions = _parse(ChampionFile.model_validate_json, raw["champion"], "champion.json")
        items = _parse(ItemFile.model_validate_json, raw["item"], "item.json")
        trees = _parse(_RUNES.validate_json, raw["runesReforged"], "runesReforged.json")
        spells = _parse(SpellFile.model_validate_json, raw["summoner"], "summoner.json")
        return Catalog(
            version=version,
            locale=locale,
            champions={
                c.key: Champion(c.key, c.id, c.name, c.image.full) for c in champions.data.values()
            },
            items={
                item_id: Item(item_id, item.name, item.gold.total, item.image.full)
                for item_id, item in items.data.items()
                if item.gold.purchasable
            },
            rune_trees={tree.id: _tree(tree) for tree in trees},
            spells={
                s.key: SummonerSpell(s.key, s.id, s.name, s.image.full)
                for s in spells.data.values()
            },
        )

    async def icon(self, kind: IconKind, version: str, name: str) -> bytes:
        """PNG bytes, from the cache or downloaded once."""
        if not _ICON.fullmatch(name) or not _VERSION.fullmatch(version):
            raise NotFoundError(f"bad icon reference {name!r}")
        folder = "rune" if kind is IconKind.RUNE else f"{version}/{kind.value}"
        path = self._cache / "img" / folder / name
        if path.is_file():
            return path.read_bytes()
        url = (
            f"/cdn/img/{name}"
            if kind is IconKind.RUNE
            else f"/cdn/{version}/img/{kind.value}/{name}"
        )
        data = await self._get(url)
        if not data.startswith(b"\x89PNG"):
            raise InvalidPayloadError(SOURCE, f"{kind.value} icon is not a PNG")
        _write_atomically(path, data)
        return data

    async def _dataset(self, version: str, locale: str, name: str) -> bytes:
        path = self._cache / version / locale / f"{name}.json"
        if path.is_file():
            return path.read_bytes()
        data = await self._get(f"/cdn/{version}/data/{locale}/{name}.json")
        _write_atomically(path, data)
        return data

    async def _get(self, path: str) -> bytes:
        retrying = AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=self._wait,
            retry=retry_if_exception_type(_TransientError),
            reraise=True,
        )
        try:
            async for attempt in retrying:
                with attempt:
                    return await self._get_once(path)
        except _TransientError as exc:
            raise SourceUnavailableError(SOURCE, str(exc)) from exc
        raise SourceUnavailableError(SOURCE, "no attempt made")  # pragma: no cover

    async def _get_once(self, path: str) -> bytes:
        try:
            response = await self._http.get(self._base + path, timeout=TIMEOUT)
        except httpx2.TimeoutException as exc:
            raise _TransientError(f"timeout on {path}") from exc
        except httpx2.TransportError as exc:
            raise _TransientError(f"cannot reach {path}: {type(exc).__name__}") from exc
        if response.status_code == _NOT_FOUND:
            raise NotFoundError(f"{SOURCE} has no {path}")
        if response.status_code in _TRANSIENT_STATUS:
            raise _TransientError(f"HTTP {response.status_code} on {path}")
        if response.is_error:
            raise SourceUnavailableError(SOURCE, f"HTTP {response.status_code} on {path}")
        return response.content


def _parse[T](validate: Callable[[bytes], T], raw: bytes, what: str) -> T:
    try:
        return validate(raw)
    except ValidationError as exc:
        raise InvalidPayloadError(SOURCE, f"{what}: {exc.error_count()} validation errors") from exc


def _tree(tree: RuneTreeData) -> RuneTree:
    slots = tuple(
        tuple(Rune(r.id, r.key, r.name, r.icon) for r in slot.runes) for slot in tree.slots
    )
    return RuneTree(tree.id, tree.key, tree.name, tree.icon, slots)


def _write_atomically(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
