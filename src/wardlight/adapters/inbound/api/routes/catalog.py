"""`/api/catalog`: the static game data in use, and its icons.

Icons are served here so the webview loads no remote content; the UI fetches them with the token
and shows `blob:` URLs (ADR 0010).
"""

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from wardlight.application.catalog import CatalogService
from wardlight.domain.catalog import IconKind
from wardlight.domain.errors import InvalidPayloadError, NotFoundError, SourceUnavailableError

ICON_CACHE = "private, max-age=604800, immutable"
_NOT_FOUND, _BAD_GATEWAY, _UNAVAILABLE = 404, 502, 503


class CatalogOut(BaseModel):
    """Version and size of the catalog in use."""

    version: str
    patch: str
    locale: str
    champions: int
    items: int
    runes: int
    spells: int


def build_router(catalog: CatalogService) -> APIRouter:
    """Router for the catalog endpoints."""
    router = APIRouter(prefix="/catalog", tags=["catalog"])

    @router.get("", operation_id="getCatalog")
    async def get_catalog() -> CatalogOut:
        try:
            current = await catalog.current()
        except SourceUnavailableError as exc:
            raise HTTPException(_UNAVAILABLE, "Game data is not available yet") from exc
        except InvalidPayloadError as exc:
            raise HTTPException(_BAD_GATEWAY, "Game data could not be read") from exc
        return CatalogOut(
            version=current.version,
            patch=current.patch,
            locale=current.locale,
            champions=len(current.champions),
            items=len(current.items),
            runes=len(current.runes()),
            spells=len(current.spells),
        )

    @router.get(
        "/icons/{kind}/{name:path}",
        operation_id="getIcon",
        response_class=Response,
        responses={200: {"content": {"image/png": {}}, "description": "PNG icon"}},
    )
    async def get_icon(kind: IconKind, name: str) -> Response:
        try:
            data = await catalog.icon(kind, name)
        except NotFoundError as exc:
            raise HTTPException(_NOT_FOUND, "Unknown icon") from exc
        except SourceUnavailableError as exc:
            raise HTTPException(_UNAVAILABLE, "Icon is not available yet") from exc
        except InvalidPayloadError as exc:
            raise HTTPException(_BAD_GATEWAY, "Icon could not be read") from exc
        return Response(data, media_type="image/png", headers={"Cache-Control": ICON_CACHE})

    return router
