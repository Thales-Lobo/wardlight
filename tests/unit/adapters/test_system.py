import asyncio
import os
import socket
from pathlib import Path

import httpx2
import pytest

from wardlight.adapters.outbound.llm.ollama import OllamaServer
from wardlight.adapters.outbound.system.host import Host
from wardlight.adapters.outbound.system.routes import RouteProber, default_gateway
from wardlight.domain.doctor import RouteResult
from wardlight.domain.errors import InvalidPayloadError, SourceUnavailableError

ROUTE_TABLE = """Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT
eth0\t0010A8C0\t00000000\t0001\t0\t0\t0\t00FFFFFF\t0\t0\t0
eth0\t00000000\t010FA8C0\t0003\t0\t0\t0\t00000000\t0\t0\t0
"""


def test_the_default_gateway_is_read_from_the_route_table(tmp_path: Path) -> None:
    table = tmp_path / "route"
    table.write_text(ROUTE_TABLE, encoding="ascii")
    assert default_gateway(table) == "192.168.15.1"
    assert default_gateway(tmp_path / "missing") is None
    table.write_text(ROUTE_TABLE.splitlines()[0] + "\n", encoding="ascii")
    assert default_gateway(table) is None


def test_candidates_never_repeat_a_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.platform", "linux")
    assert RouteProber(lambda: "127.0.0.1").candidates() == ["127.0.0.1", "host.docker.internal"]
    assert RouteProber(lambda: "10.0.0.1").candidates()[-1] == "10.0.0.1"
    monkeypatch.setattr("sys.platform", "win32")
    assert RouteProber(lambda: "10.0.0.1").candidates() == ["127.0.0.1", "host.docker.internal"]


async def test_a_listening_port_connects() -> None:
    # A plain listening socket: the kernel completes the handshake from the backlog, and closing
    # it leaves no asyncio transport behind for the garbage collector to warn about.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        assert await RouteProber().connect("127.0.0.1", port) is RouteResult.CONNECTS


async def test_a_refused_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    # Simulated: under WSL's mirrored networking a closed loopback port may be forwarded to Windows.
    async def refused(*_: object, **__: object) -> None:
        raise ConnectionRefusedError

    monkeypatch.setattr("asyncio.open_connection", refused)
    assert await RouteProber().connect("127.0.0.1", 2999) is RouteResult.REFUSED


async def test_unresolved_and_silent_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    loop = asyncio.get_running_loop()

    async def no_dns(*_: object, **__: object) -> list[object]:
        raise OSError("no such host")

    monkeypatch.setattr(loop, "getaddrinfo", no_dns)
    assert await RouteProber().connect("host.docker.internal", 2999) is RouteResult.UNRESOLVED

    async def any_address(*_: object, **__: object) -> list[object]:
        return [("inet", "stream", 6, "", ("10.0.0.1", 2999))]

    async def silent(*_: object, **__: object) -> None:
        await asyncio.sleep(1)

    monkeypatch.setattr(loop, "getaddrinfo", any_address)
    monkeypatch.setattr("asyncio.open_connection", silent)
    assert await RouteProber(timeout_s=0.01).connect("10.0.0.1", 2999) is RouteResult.TIMEOUT


def test_host_figures(tmp_path: Path) -> None:
    host = Host()
    figures = host.process()
    assert figures.rss_bytes > 0
    assert figures.cpu_percent >= 0
    assert host.free_bytes(tmp_path / "not" / "created" / "yet") > 0
    (tmp_path / "file").write_bytes(b"12345")
    assert host.file_bytes(tmp_path / "file") == 5
    assert host.file_bytes(tmp_path / "missing") == 0
    assert os.getpid() > 0


def ollama(handler: httpx2.MockTransport) -> OllamaServer:
    return OllamaServer("http://127.0.0.1:11434", transport=handler)


async def test_ollama_lists_installed_models() -> None:
    tags = {"models": [{"name": "qwen3:8b", "size": 1}, {"name": "llama3.2:3b"}]}
    server = ollama(httpx2.MockTransport(lambda _: httpx2.Response(200, json=tags)))
    assert await server.installed() == ["llama3.2:3b", "qwen3:8b"]
    await server.aclose()


@pytest.mark.parametrize(
    ("handler", "error"),
    [
        (
            lambda r: (_ for _ in ()).throw(httpx2.ConnectError("down", request=r)),
            SourceUnavailableError,
        ),
        (
            lambda r: (_ for _ in ()).throw(httpx2.ReadTimeout("slow", request=r)),
            SourceUnavailableError,
        ),
        (lambda _: httpx2.Response(500), SourceUnavailableError),
        (lambda _: httpx2.Response(200, json={"models": "many"}), InvalidPayloadError),
    ],
)
async def test_ollama_failures(handler: object, error: type[Exception]) -> None:
    server = ollama(httpx2.MockTransport(handler))  # type: ignore[arg-type]
    with pytest.raises(error):
        await server.installed()
    await server.aclose()
