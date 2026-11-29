"""Run the HTTP server on a pre-bound socket and announce readiness (desktop sidecar).

The desktop shell starts `wardlight serve --port 0 --token-stdin`, writes the per-launch token as
the first line of stdin, and waits for `WARDLIGHT_READY {"port": N}` on stdout (docs/adr/0006).
"""

import json
import socket
import sys
from collections.abc import Callable
from typing import TextIO

import uvicorn
from starlette.types import ASGIApp

READY_PREFIX = "WARDLIGHT_READY "
MIN_TOKEN_LENGTH = 32


class TokenError(ValueError):
    """The token read from stdin is missing or too short."""


def read_token(stream: TextIO) -> str:
    """Read the API token from the first line of a stream."""
    token = stream.readline().strip()
    if len(token) < MIN_TOKEN_LENGTH:
        raise TokenError(f"expected a token of at least {MIN_TOKEN_LENGTH} characters on stdin")
    return token


def bind_socket(host: str, port: int) -> socket.socket:
    """Bind and listen on host:port (port 0 picks a free port)."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    if sys.platform == "win32":
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.listen(128)
    return sock


def ready_line(port: int) -> str:
    """Line printed on stdout once the server accepts connections."""
    return READY_PREFIX + json.dumps({"port": port})


class AnnouncingServer(uvicorn.Server):
    """uvicorn server that calls `on_ready` after startup succeeds."""

    def __init__(self, config: uvicorn.Config, on_ready: Callable[[], None]) -> None:
        super().__init__(config)
        self._on_ready = on_ready

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        """Start serving, then announce readiness."""
        await super().startup(sockets=sockets)
        if self.started:
            self._on_ready()


def make_server(api: ASGIApp, on_ready: Callable[[], None]) -> AnnouncingServer:
    """Uvicorn server with our logging (no uvicorn log config) and no server/date headers."""
    config = uvicorn.Config(
        api,
        log_config=None,
        access_log=False,
        lifespan="on",
        proxy_headers=False,
        server_header=False,
        date_header=False,
    )
    return AnnouncingServer(config, on_ready)


def announce(port: int, stream: TextIO) -> None:
    """Write the ready line and flush, so the desktop shell sees it immediately."""
    stream.write(ready_line(port) + "\n")
    stream.flush()
