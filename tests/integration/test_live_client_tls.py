"""TLS to the Live Client Data API against a real local HTTPS server (docs/ARCHITECTURE.md §9)."""

import asyncio
import json
import ssl
from pathlib import Path
from typing import Any

import pytest
import trustme

from tests.conftest import REPO_ROOT
from tests.integration.tls_server import handshake, https_server
from wardlight.adapters.outbound.live_client.client import LiveClient, tls_context_for
from wardlight.domain.errors import SourceUnavailableError

GAME: dict[str, Any] = json.loads(
    (REPO_ROOT / "tests" / "fixtures" / "live_client" / "allgamedata.json").read_text("utf-8")
)


def client_for(tmp_path: Path, port: int, ca_pem: bytes) -> LiveClient:
    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(ca_pem)
    return LiveClient(f"https://127.0.0.1:{port}", ca_path=ca_path)


async def test_a_certificate_for_127_0_0_1_from_the_trusted_ca_is_accepted(tmp_path: Path) -> None:
    ca = trustme.CA()
    with https_server(GAME, ca.issue_cert("127.0.0.1").configure_cert) as port:
        client = client_for(tmp_path, port, ca.cert_pem.bytes())
        snapshot = await client.snapshot()
        await client.aclose()
    assert snapshot is not None
    assert snapshot.game_time_s == pytest.approx(905.42)


async def test_on_127_0_0_1_the_certificate_must_name_it(tmp_path: Path) -> None:
    ca = trustme.CA()
    with https_server(GAME, ca.issue_cert("rclient").configure_cert) as port:
        client = client_for(tmp_path, port, ca.cert_pem.bytes())
        with pytest.raises(SourceUnavailableError, match="does not name this host"):
            await client.snapshot()
        await client.aclose()


async def test_a_server_with_another_ca_is_refused(tmp_path: Path) -> None:
    with https_server(GAME, trustme.CA().issue_cert("127.0.0.1").configure_cert) as port:
        client = client_for(tmp_path, port, trustme.CA().cert_pem.bytes())
        with pytest.raises(SourceUnavailableError, match="not signed by Riot"):
            await client.snapshot()
        await client.aclose()


async def test_other_hosts_relax_only_the_host_name_check(tmp_path: Path) -> None:
    """Docker Desktop reaches the game as host.docker.internal; the certificate names 127.0.0.1."""
    ca = trustme.CA()
    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(ca.cert_pem.bytes())
    relaxed = tls_context_for("https://host.docker.internal:2999", ca_path)
    assert relaxed.check_hostname is False
    assert relaxed.verify_mode is ssl.CERT_REQUIRED
    assert tls_context_for("https://127.0.0.1:2999", ca_path).check_hostname is True
    with https_server(GAME, ca.issue_cert("127.0.0.1").configure_cert) as port:
        await asyncio.to_thread(handshake, port, relaxed, "host.docker.internal")
        strict = tls_context_for("https://127.0.0.1:2999", ca_path)
        with pytest.raises(ssl.SSLCertVerificationError):
            await asyncio.to_thread(handshake, port, strict, "host.docker.internal")
    other_ca = trustme.CA().issue_cert("127.0.0.1").configure_cert
    with (  # the chain is still verified
        https_server(GAME, other_ca) as port,
        pytest.raises(ssl.SSLCertVerificationError),
    ):
        await asyncio.to_thread(handshake, port, relaxed, "host.docker.internal")
