"""TLS to the game and the client: trust only Riot's game CA (docs/ARCHITECTURE.md §9)."""

import ssl
from pathlib import Path

# OpenSSL verification results for a certificate that does not name the host (X509_V_ERR_*).
_NAME_MISMATCH = frozenset({62, 63, 64})  # host name, e-mail, IP address


def riot_tls_context(ca_path: Path, *, check_hostname: bool) -> ssl.SSLContext:
    """A context that trusts only `certs/riotgames.pem`.

    Chain and signature verification are always on. Two checks are relaxed because Riot's local
    certificates cannot pass them: `check_hostname=False` skips the host-name check where the name
    cannot match (the LCU's CN is `rclient`; the game's certificate names `127.0.0.1` only), and
    X.509 strict mode (on by default since Python 3.13) is off because the client's certificate has
    no Authority Key Identifier.
    """
    context = ssl.create_default_context(cafile=str(ca_path))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = check_hostname
    context.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return context


def certificate_rejection(error: BaseException) -> str | None:
    """Why the server's certificate was refused, or None if the error has another cause."""
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        if isinstance(current, ssl.SSLCertVerificationError):
            if getattr(current, "verify_code", None) in _NAME_MISMATCH:
                return "certificate does not name this host"
            return "certificate not signed by Riot (riotgames.pem)"
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return None
