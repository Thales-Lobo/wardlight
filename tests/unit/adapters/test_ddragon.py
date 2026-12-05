from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from tenacity import wait_none

from tests.conftest import REPO_ROOT
from wardlight.adapters.outbound.ddragon.client import DataDragon
from wardlight.domain.catalog import IconKind
from wardlight.domain.errors import InvalidPayloadError, NotFoundError, SourceUnavailableError

FIXTURES = REPO_ROOT / "tests" / "fixtures" / "ddragon"
PNG = b"\x89PNG\r\n\x1a\nfake-icon"
VERSION = "16.23.1"


def cdn(request: httpx2.Request) -> httpx2.Response:
    path = request.url.path
    if path == "/api/versions.json":
        return httpx2.Response(200, content=(FIXTURES / "versions.json").read_bytes())
    prefix = f"/cdn/{VERSION}/data/"
    if path.startswith(prefix):
        file = FIXTURES / VERSION / path.removeprefix(prefix)
        return (
            httpx2.Response(200, content=file.read_bytes())
            if file.is_file()
            else httpx2.Response(404)
        )
    if path.endswith(".png"):
        return httpx2.Response(200, content=PNG)
    return httpx2.Response(404)


class Recorder:
    def __init__(self, handler: Callable[[httpx2.Request], httpx2.Response]) -> None:
        self.handler = handler
        self.paths: list[str] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.paths.append(request.url.path)
        return self.handler(request)


def make(
    tmp_path: Path, handler: Callable[[httpx2.Request], httpx2.Response] = cdn
) -> tuple[DataDragon, Recorder]:
    recorder = Recorder(handler)
    http = httpx2.AsyncClient(transport=httpx2.MockTransport(recorder))
    return DataDragon(http, tmp_path / "ddragon", retry_wait=wait_none()), recorder


async def test_versions_are_sorted_and_filtered(tmp_path: Path) -> None:
    source, _ = make(tmp_path)
    assert await source.versions() == ["16.23.1", "16.22.1", "16.9.2"]


async def test_catalog_is_built_validated_and_cached(tmp_path: Path) -> None:
    source, recorder = make(tmp_path)
    catalog = await source.catalog(VERSION, "en_US")
    assert catalog.patch == "16.23"
    assert catalog.champions[103].name == "Ahri"
    assert catalog.champions[86].key == "Garen"
    assert set(catalog.items) == {1001, 3157}  # not purchasable: dropped
    assert catalog.items[3157].gold == 3250
    assert [r.name for r in catalog.rune_trees[8100].keystones] == ["Electrocute", "Dark Harvest"]
    assert catalog.spells[4].name == "Flash"
    assert catalog.allowed_ids()[IconKind.RUNE] == {8100, 8200, 8112, 8128, 8126, 8229}
    assert len(recorder.paths) == 4
    again = await source.catalog(VERSION, "en_US")
    assert again == catalog
    assert len(recorder.paths) == 4  # served from the cache
    assert source.cached_versions() == [VERSION]


async def test_bad_version_or_locale_is_refused_before_any_request(tmp_path: Path) -> None:
    source, recorder = make(tmp_path)
    for version, locale in (("../16.23.1", "en_US"), (VERSION, "en_US/../x")):
        with pytest.raises(InvalidPayloadError):
            await source.catalog(version, locale)
    assert recorder.paths == []


async def test_invalid_json_is_reported(tmp_path: Path) -> None:
    def broken(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("champion.json"):
            return httpx2.Response(200, content=b'{"data": {"Ahri": {"key": "not-a-number"}}}')
        return cdn(request)

    source, _ = make(tmp_path, broken)
    with pytest.raises(InvalidPayloadError, match=r"champion\.json"):
        await source.catalog(VERSION, "en_US")


async def test_transient_errors_are_retried(tmp_path: Path) -> None:
    attempts = {"count": 0}

    def flaky(request: httpx2.Request) -> httpx2.Response:
        attempts["count"] += 1
        return httpx2.Response(503) if attempts["count"] < 3 else cdn(request)

    source, _ = make(tmp_path, flaky)
    assert (await source.versions())[0] == VERSION
    assert attempts["count"] == 3


@pytest.mark.parametrize(
    "failure",
    [
        lambda request: httpx2.Response(503),
        lambda request: (_ for _ in ()).throw(httpx2.ConnectError("down", request=request)),
        lambda request: (_ for _ in ()).throw(httpx2.ReadTimeout("slow", request=request)),
    ],
)
async def test_persistent_failures_become_source_unavailable(
    tmp_path: Path, failure: Callable[[httpx2.Request], httpx2.Response]
) -> None:
    source, recorder = make(tmp_path, failure)
    with pytest.raises(SourceUnavailableError):
        await source.versions()
    assert len(recorder.paths) == 3


async def test_other_http_errors(tmp_path: Path) -> None:
    source, _ = make(tmp_path, lambda request: httpx2.Response(403))
    with pytest.raises(SourceUnavailableError, match="403"):
        await source.versions()
    missing, _ = make(tmp_path, lambda request: httpx2.Response(404))
    with pytest.raises(NotFoundError):
        await missing.versions()


async def test_icons_are_downloaded_once_and_checked(tmp_path: Path) -> None:
    source, recorder = make(tmp_path)
    assert await source.icon(IconKind.CHAMPION, VERSION, "Ahri.png") == PNG
    assert await source.icon(IconKind.CHAMPION, VERSION, "Ahri.png") == PNG
    rune = "perk-images/Styles/Domination/Electrocute/Electrocute.png"
    assert await source.icon(IconKind.RUNE, VERSION, rune) == PNG
    assert recorder.paths == [
        f"/cdn/{VERSION}/img/champion/Ahri.png",
        f"/cdn/img/{rune}",
    ]


@pytest.mark.parametrize("name", ["../secret.png", "a/../../b.png", "/etc/x.png", "icon.svg", ""])
async def test_icon_names_cannot_escape(tmp_path: Path, name: str) -> None:
    source, recorder = make(tmp_path)
    with pytest.raises(NotFoundError):
        await source.icon(IconKind.ITEM, VERSION, name)
    assert recorder.paths == []


async def test_non_png_icons_are_refused(tmp_path: Path) -> None:
    source, _ = make(tmp_path, lambda request: httpx2.Response(200, content=b"<html>"))
    with pytest.raises(InvalidPayloadError):
        await source.icon(IconKind.ITEM, VERSION, "1001.png")
