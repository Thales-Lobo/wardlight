"""Which network route reaches the game (the doctor's live probe, docs/DEPLOYMENT.md §2).

From Docker or WSL the game may answer on 127.0.0.1 (mirrored networking, host network),
`host.docker.internal` (Docker Desktop) or the Windows host's address (the default gateway in WSL's
NAT mode). The probe only opens and closes a TCP connection to each; it sends nothing.
"""

import asyncio
import socket
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Final

from wardlight.domain.doctor import RouteResult

CONNECT_TIMEOUT_S: Final = 0.8
LOOPBACK: Final = "127.0.0.1"
DOCKER_HOST: Final = "host.docker.internal"
_ROUTE_TABLE = Path("/proc/net/route")
_DEFAULT_ROUTE = "00000000"
_GATEWAY_FLAG = 0x2


def default_gateway(route_table: Path = _ROUTE_TABLE) -> str | None:
    """The IPv4 default gateway on Linux (the Windows host, seen from WSL in NAT mode)."""
    try:
        lines = route_table.read_text("ascii").splitlines()[1:]
    except OSError:
        return None
    for line in lines:
        fields = line.split()
        if len(fields) > 3 and fields[1] == _DEFAULT_ROUTE and int(fields[3], 16) & _GATEWAY_FLAG:  # noqa: PLR2004
            return socket.inet_ntoa(int(fields[2], 16).to_bytes(4, "little"))
    return None


class RouteProber:
    """`NetworkProbe` port: TCP connection attempts to candidate hosts."""

    def __init__(
        self,
        gateway: Callable[[], str | None] = default_gateway,
        *,
        timeout_s: float = CONNECT_TIMEOUT_S,
    ) -> None:
        self._gateway = gateway
        self._timeout_s = timeout_s

    def candidates(self) -> list[str]:
        """Hosts worth trying, in order, without duplicates."""
        hosts = [LOOPBACK, DOCKER_HOST]
        if sys.platform == "linux" and (gateway := self._gateway()) is not None:
            hosts.append(gateway)
        return list(dict.fromkeys(hosts))

    async def connect(self, host: str, port: int) -> RouteResult:
        """Open and close one TCP connection."""
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(
                host, port, type=socket.SOCK_STREAM
            )
        except OSError:
            return RouteResult.UNRESOLVED
        if not infos:
            return RouteResult.UNRESOLVED
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port), timeout=self._timeout_s
            )
        except TimeoutError:
            return RouteResult.TIMEOUT
        except OSError:
            return RouteResult.REFUSED
        writer.close()
        await writer.wait_closed()
        return RouteResult.CONNECTS
