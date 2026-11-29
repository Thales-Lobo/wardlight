"""Serve the built web app with client-side routing (Docker and native modes)."""

from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

_INDEX = "index.html"
_NOT_FOUND = 404


class SpaStaticFiles(StaticFiles):
    """Static files where unknown non-API paths fall back to `index.html`."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Serve a file, or the app shell for client-side routes."""
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=_NOT_FOUND)
        try:
            response = await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != _NOT_FOUND:
                raise
            response = await super().get_response(_INDEX, scope)
        if path in {"", ".", _INDEX}:
            response.headers["Cache-Control"] = "no-cache"
        return response


def mount_web(app: FastAPI, web_dist: Path) -> None:
    """Mount the web app at `/` (after the API routes, which take precedence)."""
    app.mount("/", SpaStaticFiles(directory=web_dist, html=True), name="web")
