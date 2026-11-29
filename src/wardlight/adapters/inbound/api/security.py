"""Request checks for the local API (docs/SECURITY_MODEL.md, B6; docs/adr/0006).

- `Host` header allow-list with strict parsing, against DNS rebinding.
- Cross-site requests refused on protected paths (`Origin`, `Sec-Fetch-Site`), and on every
  state-changing request, against CSRF and cross-site reads.
- Bearer token on protected paths when a token is configured (always in the desktop app), checked
  on the normalised path, with repeated failures answered by `429`.
- Security headers on every response (CSP with `frame-ancestors 'none'`, nosniff, no referrer).
"""

import hmac
import re
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_BEARER = "bearer "
_UNAUTHORIZED = 401
_TOO_MANY = 429
_HOST = re.compile(
    r"^(?:\[(?P<ipv6>[0-9a-f:.]+)\]|(?P<name>[a-z0-9.-]+)|(?P<bare_ipv6>[0-9a-f:]+))"
    r"(?::(?P<port>\d{1,5}))?$"
)
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; object-src 'none'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
SECURITY_HEADERS: tuple[tuple[str, str], ...] = (
    ("Content-Security-Policy", CONTENT_SECURITY_POLICY),
    ("X-Frame-Options", "DENY"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()"),
)


@dataclass(frozen=True, slots=True)
class Rejection:
    """Why a request is refused."""

    status: int
    detail: str
    retry_after: int | None = None


def host_name(host_header: str) -> str | None:
    """Host name of a `Host` header, lower-cased (`[::1]:8765` -> `::1`); None when malformed."""
    match = _HOST.match(host_header.strip().lower())
    if match is None:
        return None
    return match["ipv6"] or match["name"] or match["bare_ipv6"]


def bearer_token(authorization: str) -> str | None:
    """Token from an `Authorization: Bearer <token>` header, if present."""
    if authorization[: len(_BEARER)].lower() != _BEARER:
        return None
    token = authorization[len(_BEARER) :].strip()
    return token or None


def normalized_path(path: str) -> str:
    """Path for access decisions: no empty or dot segments, backslash as `/`, case-folded.

    Routing is exact and case-sensitive, so `//api/x` or `/API/x` never reach an API route, but
    the token check must not depend on that.
    """
    parts: list[str] = []
    for segment in path.replace("\\", "/").split("/"):
        if segment in {"", "."}:
            continue
        if segment == "..":
            if parts:
                parts.pop()
            continue
        parts.append(segment.casefold())
    return "/" + "/".join(parts)


def _under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


@dataclass(frozen=True, slots=True)
class SecurityPolicy:
    """What the API accepts. Empty `allowed_hosts` = any host (LAN mode, token required)."""

    allowed_hosts: frozenset[str]
    allowed_origins: frozenset[str]
    token: str | None = None
    protected_prefixes: tuple[str, ...] = ("/api", "/metrics")

    def is_protected(self, path: str) -> bool:
        """Whether a path belongs to the API (token, cross-site and caching rules apply)."""
        clean = normalized_path(path)
        return any(_under(clean, prefix) for prefix in self.protected_prefixes)

    def requires_token(self, path: str) -> bool:
        """Whether a request to this path must carry the bearer token."""
        return self.token is not None and self.is_protected(path)

    def check(self, *, method: str, path: str, headers: Mapping[str, str]) -> Rejection | None:
        """Return why the request must be refused, or None to let it through."""
        if self.allowed_hosts and host_name(headers.get("host", "")) not in self.allowed_hosts:
            return Rejection(400, "Invalid Host header")
        if method == "OPTIONS":
            return None  # CORS preflight, answered by the CORS middleware
        if self._cross_site(method, path, headers):
            return Rejection(403, "Origin not allowed")
        if self.requires_token(path):
            supplied = bearer_token(headers.get("authorization", ""))
            if supplied is None or not hmac.compare_digest(supplied, self.token or ""):
                return Rejection(_UNAUTHORIZED, "Missing or invalid API token")
        return None

    def _cross_site(self, method: str, path: str, headers: Mapping[str, str]) -> bool:
        origin = headers.get("origin")
        foreign_origin = origin is not None and origin not in self.allowed_origins
        if method not in SAFE_METHODS:
            return foreign_origin
        if not self.is_protected(path):
            return False
        cross_site_fetch = headers.get("sec-fetch-site") == "cross-site" and (
            origin is None or foreign_origin
        )
        return foreign_origin or cross_site_fetch


@dataclass(slots=True)
class FailureLimiter:
    """Counts failed token checks per client and blocks a client after too many in a window."""

    max_failures: int = 10
    window_seconds: float = 60.0
    max_clients: int = 1024
    clock: Callable[[], float] = time.monotonic
    _failures: dict[str, deque[float]] = field(default_factory=dict)

    def retry_after(self, client: str) -> int | None:
        """Seconds until the client may try again, or None when it is not blocked."""
        recent = self._recent(client)
        if len(recent) < self.max_failures:
            return None
        return max(1, int(recent[0] + self.window_seconds - self.clock()) + 1)

    def record_failure(self, client: str) -> None:
        """Remember one failed attempt."""
        if client not in self._failures and len(self._failures) >= self.max_clients:
            self._failures.pop(next(iter(self._failures)))
        self._recent(client).append(self.clock())

    def _recent(self, client: str) -> deque[float]:
        attempts = self._failures.setdefault(client, deque(maxlen=self.max_failures))
        horizon = self.clock() - self.window_seconds
        while attempts and attempts[0] <= horizon:
            attempts.popleft()
        return attempts


class SecurityMiddleware:
    """Pure ASGI middleware applying a `SecurityPolicy` (keeps SSE streaming intact)."""

    def __init__(
        self, app: ASGIApp, policy: SecurityPolicy, limiter: FailureLimiter | None = None
    ) -> None:
        self.app = app
        self.policy = policy
        self.limiter = limiter if limiter is not None else FailureLimiter()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Refuse or forward an HTTP request, adding security headers to the response."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]
        send = self._with_headers(send, no_store=self.policy.is_protected(path))
        rejection = self._rejection(scope, path)
        if rejection is None:
            await self.app(scope, receive, send)
            return
        extra = {"WWW-Authenticate": "Bearer"} if rejection.status == _UNAUTHORIZED else {}
        if rejection.retry_after is not None:
            extra["Retry-After"] = str(rejection.retry_after)
        response = JSONResponse({"detail": rejection.detail}, rejection.status, headers=extra)
        await response(scope, receive, send)

    def _rejection(self, scope: Scope, path: str) -> Rejection | None:
        client = scope["client"][0] if scope.get("client") else "unknown"
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        if self.policy.requires_token(path) and scope["method"] != "OPTIONS":
            wait = self.limiter.retry_after(client)
            if wait is not None:
                return Rejection(_TOO_MANY, "Too many failed attempts", retry_after=wait)
        rejection = self.policy.check(method=scope["method"], path=path, headers=headers)
        if rejection is not None and rejection.status == _UNAUTHORIZED:
            self.limiter.record_failure(client)
        return rejection

    @staticmethod
    def _with_headers(send: Send, *, no_store: bool) -> Send:
        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS:
                    headers.setdefault(name, value)
                if no_store:
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        return send_with_headers
