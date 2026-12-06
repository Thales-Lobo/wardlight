"""TLS to the LCU against a real local HTTPS server (docs/ARCHITECTURE.md §9)."""

import asyncio
import http.server
import json
import socket
import ssl
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import trustme
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from tests.conftest import REPO_ROOT
from wardlight.adapters.outbound.game.tls import certificate_rejected, riot_tls_context
from wardlight.adapters.outbound.lcu.client import LcuClient
from wardlight.domain.errors import SourceUnavailableError

PASSWORD = "canary-lcu-password-0001"


class _Phase(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = json.dumps("ChampSelect").encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        """Silence the request log."""


@contextmanager
def lcu_server(configure: Callable[[ssl.SSLContext], None]) -> Iterator[int]:
    """An HTTPS server on 127.0.0.1 that answers like the LCU's gameflow phase."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Phase)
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


def client_for(tmp_path: Path, port: int, ca_pem: bytes) -> LcuClient:
    lockfile = tmp_path / "lockfile"
    lockfile.write_text(f"LeagueClient:1:{port}:{PASSWORD}:https", encoding="utf-8")
    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(ca_pem)
    return LcuClient(lockfile, ca_path=ca_path, on_secret_seen=lambda _: None)


def riot_like_chain(tmp_path: Path) -> tuple[bytes, Callable[[ssl.SSLContext], None]]:
    """A CA and an `rclient` certificate with no Authority Key Identifier, as the client has."""
    now = datetime.now(UTC)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test Game Engineering CA")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "rclient")]))
        .issuer_name(ca_name)
        .public_key(leaf_key.public_key())
        .serial_number(2)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .sign(ca_key, hashes.SHA256())
    )
    chain = tmp_path / "server.pem"
    chain.write_bytes(
        leaf.public_bytes(serialization.Encoding.PEM)
        + leaf_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return ca.public_bytes(serialization.Encoding.PEM), lambda context: context.load_cert_chain(
        chain
    )


async def test_a_certificate_from_the_trusted_ca_is_accepted_despite_its_name(
    tmp_path: Path,
) -> None:
    ca = trustme.CA()
    with lcu_server(ca.issue_cert("rclient").configure_cert) as port:  # CN never matches the IP
        client = client_for(tmp_path, port, ca.cert_pem.bytes())
        assert await client.gameflow_phase() == "ChampSelect"
        await client.aclose()


async def test_a_certificate_without_authority_key_identifier_is_accepted(tmp_path: Path) -> None:
    """Regression: X.509 strict mode (Python 3.13+) refused the real client's certificate."""
    ca_pem, configure = riot_like_chain(tmp_path)
    with lcu_server(configure) as port:
        strict = ssl.create_default_context(cadata=ca_pem.decode())
        strict.minimum_version = ssl.TLSVersion.TLSv1_2
        strict.check_hostname = False
        with pytest.raises(ssl.SSLCertVerificationError, match="Authority Key Identifier"):
            await asyncio.to_thread(_handshake, port, strict)
        client = client_for(tmp_path, port, ca_pem)
        assert await client.gameflow_phase() == "ChampSelect"
        await client.aclose()


def _handshake(port: int, context: ssl.SSLContext) -> None:
    with (
        socket.create_connection(("127.0.0.1", port), timeout=5) as sock,
        context.wrap_socket(sock),
    ):
        pass


async def test_a_server_with_another_ca_is_refused(tmp_path: Path) -> None:
    with lcu_server(trustme.CA().issue_cert("rclient").configure_cert) as port:
        client = client_for(tmp_path, port, trustme.CA().cert_pem.bytes())
        with pytest.raises(SourceUnavailableError, match="not signed by Riot"):
            await client.gameflow_phase()
        await client.aclose()


def test_the_context_trusts_only_riots_ca_and_keeps_chain_verification() -> None:
    context = riot_tls_context(REPO_ROOT / "certs" / "riotgames.pem", check_hostname=False)
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname is False
    assert not context.verify_flags & ssl.VERIFY_X509_STRICT
    assert context.minimum_version is ssl.TLSVersion.TLSv1_2
    assert len(context.get_ca_certs()) == 1
    strict = riot_tls_context(REPO_ROOT / "certs" / "riotgames.pem", check_hostname=True)
    assert strict.check_hostname


def test_certificate_rejection_is_found_through_the_exception_chain() -> None:
    wrapped = ConnectionError("wrapped")
    wrapped.__cause__ = ssl.SSLCertVerificationError("certificate verify failed")
    assert certificate_rejected(wrapped)
    assert not certificate_rejected(ConnectionRefusedError())
