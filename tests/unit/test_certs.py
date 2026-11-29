import hashlib
import re
import ssl

from tests.conftest import REPO_ROOT
from wardlight.config import default_riot_ca_path

CERT = REPO_ROOT / "certs" / "riotgames.pem"
SOURCE = REPO_ROOT / "certs" / "SOURCE.md"


def test_certificate_matches_documented_sha256() -> None:
    documented = re.search(r"SHA-256 \(file\) \| `([0-9a-f]{64})`", SOURCE.read_text("utf-8"))
    assert documented is not None
    assert hashlib.sha256(CERT.read_bytes()).hexdigest() == documented.group(1)


def test_certificate_loads_as_trust_anchor() -> None:
    context = ssl.create_default_context(cafile=str(CERT))
    assert any(
        "LoL Game Engineering Certificate Authority" in str(cert.get("subject"))
        for cert in context.get_ca_certs()
    )


def test_default_path_points_to_bundled_certificate() -> None:
    assert default_riot_ca_path() == CERT
