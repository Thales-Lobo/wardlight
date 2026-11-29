"""Request checks for the local API (docs/adr/0006).

- `Host` header allow-list, against DNS rebinding.
- Bearer token on protected paths when a token is configured (always in the desktop app).
- `Origin` allow-list on state-changing requests, against cross-site requests from browsers.
"""

import hmac
from collections.abc import Mapping
from dataclasses import dataclass

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_BEARER = "bearer "
_UNAUTHORIZED = 401


@dataclass(frozen=True, slots=True)
class Rejection:
    """Why a request is refused."""

    status: int
    detail: str


def host_name(host_header: str) -> str:
    """Host name part of a `Host` header, lower-cased (`[::1]:8765` -> `::1`)."""
    value = host_header.strip().lower()
    if value.startswith("["):
        return value[1 : value.find("]")] if "]" in value else value
    if value.count(":") == 1:
        return value.split(":", 1)[0]
    return value


def bearer_token(authorization: str) -> str | None:
    """Token from an `Authorization: Bearer <token>` header, if present."""
    if authorization[: len(_BEARER)].lower() != _BEARER:
        return None
    token = authorization[len(_BEARER) :].strip()
    return token or None


def _under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


@dataclass(frozen=True, slots=True)
class SecurityPolicy:
    """What the API accepts. Empty `allowed_hosts` = any host (LAN mode, token required)."""

    allowed_hosts: frozenset[str]
    allowed_origins: frozenset[str]
    token: str | None = None
    protected_prefixes: tuple[str, ...] = ("/api", "/metrics")

    def check(self, *, method: str, path: str, headers: Mapping[str, str]) -> Rejection | None:
        """Return why the request must be refused, or None to let it through."""
        if self.allowed_hosts and host_name(headers.get("host", "")) not in self.allowed_hosts:
            return Rejection(400, "Invalid Host header")
        if method == "OPTIONS":
            return None  # CORS preflight, answered by the CORS middleware
        if self.token is not None and any(_under(path, p) for p in self.protected_prefixes):
            supplied = bearer_token(headers.get("authorization", ""))
            if supplied is None or not hmac.compare_digest(supplied, self.token):
                return Rejection(_UNAUTHORIZED, "Missing or invalid API token")
        origin = headers.get("origin")
        if method not in SAFE_METHODS and origin is not None and origin not in self.allowed_origins:
            return Rejection(403, "Origin not allowed")
        return None


class SecurityMiddleware:
    """Pure ASGI middleware applying a `SecurityPolicy` (keeps SSE streaming intact)."""

    def __init__(self, app: ASGIApp, policy: SecurityPolicy) -> None:
        self.app = app
        self.policy = policy

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Refuse or forward an HTTP request."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        rejection = self.policy.check(method=scope["method"], path=scope["path"], headers=headers)
        if rejection is None:
            await self.app(scope, receive, send)
            return
        extra = {"WWW-Authenticate": "Bearer"} if rejection.status == _UNAUTHORIZED else None
        response = JSONResponse({"detail": rejection.detail}, rejection.status, headers=extra)
        await response(scope, receive, send)
