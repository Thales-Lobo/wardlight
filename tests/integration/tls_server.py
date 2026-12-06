"""A local HTTPS server for TLS tests of the game adapters (docs/ARCHITECTURE.md §9)."""

import http.server
import json
import socket
import ssl
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager


def _handler(body: bytes) -> type[http.server.BaseHTTPRequestHandler]:
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            """Silence the request log."""

    return Handler


@contextmanager
def https_server(answer: object, configure: Callable[[ssl.SSLContext], None]) -> Iterator[int]:
    """An HTTPS server on 127.0.0.1 answering every GET with `answer` as JSON; yields its port."""
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), _handler(json.dumps(answer).encode())
    )
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    configure(context)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def handshake(port: int, context: ssl.SSLContext, server_hostname: str | None = None) -> None:
    """A bare TLS handshake with the server on 127.0.0.1, sending `server_hostname` as SNI."""
    with (
        socket.create_connection(("127.0.0.1", port), timeout=5) as sock,
        context.wrap_socket(sock, server_hostname=server_hostname),
    ):
        pass
