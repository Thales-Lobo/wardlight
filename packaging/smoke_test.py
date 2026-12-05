"""Sidecar smoke test: start the backend like the desktop shell does and check the handshake.

Usage: python packaging/smoke_test.py <command...>
Example: python packaging/smoke_test.py uv run wardlight serve
         python packaging/smoke_test.py dist/wardlight-server/wardlight-server.exe serve

Checks: the ready line arrives within the budget, /api/health answers 200 with the token, 401
without it, and 400 for a foreign Host header. Standard library only, so it runs in any CI image.
"""

import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path

READY_PREFIX = "WARDLIGHT_READY "
DATABASE_FILE = "wardlight.sqlite3"  # adapters/outbound/storage/database.py
READY_BUDGET_S = 15.0  # CI machines are slower than the 5 s target in docs/TESTING.md
HTTP_OK, HTTP_BAD_REQUEST, HTTP_UNAUTHORIZED = 200, 400, 401
HTTP_UNAVAILABLE = 503


def _status(url: str, headers: dict[str, str]) -> int:
    request = urllib.request.Request(url, headers=headers)  # noqa: S310 - fixed local URL
    try:
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
            return int(response.status)
    except urllib.error.HTTPError as error:
        return int(error.code)


def _read_ready_line(process: subprocess.Popen[str]) -> tuple[str, float]:
    started = time.monotonic()
    result: list[str] = []
    reader = threading.Thread(
        target=lambda: result.append(process.stdout.readline() if process.stdout else ""),
        daemon=True,
    )
    reader.start()
    reader.join(READY_BUDGET_S)
    return (result[0] if result else ""), time.monotonic() - started


def _schema_revision(database: Path) -> str | None:
    """Alembic revision of the database the sidecar migrated at startup, if any."""
    if not database.is_file():
        return None
    with closing(sqlite3.connect(database)) as connection:
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    return str(row[0]) if row else None


def main(command: list[str]) -> int:
    """Run the smoke test against `command` (extra serve arguments are appended)."""
    token = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory() as data_dir:
        env = os.environ | {"WARDLIGHT_DATA_DIR": data_dir, "WARDLIGHT_RUNTIME": "desktop"}
        process = subprocess.Popen(  # noqa: S603 - command comes from the CI workflow
            [*command, "--port", "0", "--token-stdin"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env=env,
        )
        try:
            if process.stdin is None:
                sys.stderr.write("FAIL: could not open the sidecar's stdin\n")
                return 1
            process.stdin.write(token + "\n")
            process.stdin.flush()
            line, elapsed = _read_ready_line(process)
            if not line.startswith(READY_PREFIX):
                sys.stderr.write(f"FAIL: no ready line within {READY_BUDGET_S:.0f} s: {line!r}\n")
                return 1
            port = json.loads(line.removeprefix(READY_PREFIX))["port"]
            url = f"http://127.0.0.1:{port}/api/health"
            auth = {"Authorization": f"Bearer {token}"}
            checks = {
                "with token": (_status(url, auth), HTTP_OK),
                "without token": (_status(url, {}), HTTP_UNAUTHORIZED),
                "foreign Host": (_status(url, auth | {"Host": "evil.example"}), HTTP_BAD_REQUEST),
            }
            # Credential Manager through the frozen keyring backends (desktop runtime). Elsewhere a
            # machine may have no keyring service, which the API reports as 503.
            secrets_url = url.replace("/api/health", "/api/secrets")
            secrets_status = _status(secrets_url, auth)
            keyring_required = sys.platform == "win32" or secrets_status == HTTP_OK
            expected_secrets = HTTP_OK if keyring_required else HTTP_UNAVAILABLE
            checks["secret store"] = (secrets_status, expected_secrets)
            sys.stdout.write(f"ready in {elapsed:.2f} s on port {port}\n")
            failed = False
            for name, (got, expected) in checks.items():
                ok = got == expected
                failed |= not ok
                sys.stdout.write(f"{'ok  ' if ok else 'FAIL'} {name}: HTTP {got}\n")
            revision = _schema_revision(Path(data_dir) / DATABASE_FILE)
            failed |= revision is None
            sys.stdout.write(f"{'ok  ' if revision else 'FAIL'} database migrated: {revision}\n")
            return 1 if failed else 0
        finally:
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    if len(sys.argv) < 2:  # noqa: PLR2004
        sys.stderr.write(__doc__ or "")
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1:]))
