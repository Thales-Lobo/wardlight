"""The client's lockfile: `name:pid:port:password:protocol`, present only while the client runs.

The file is only ever read. Its password grants broad control of the client, so it is kept out of
reprs and error messages, and the caller registers it with the log redactor.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from wardlight.domain.errors import InvalidPayloadError, SourceUnavailableError

_LOCKFILE = re.compile(
    r"^[^:\r\n]{1,64}:\d{1,10}:(?P<port>\d{1,5}):(?P<password>[A-Za-z0-9_-]{8,128}):https$"
)
_MAX_BYTES = 1024


@dataclass(frozen=True, slots=True)
class Lockfile:
    """Where the client listens and how to authenticate."""

    port: int
    password: str = field(repr=False)


def parse_lockfile(text: str) -> Lockfile:
    """Parse the lockfile's single line; the contents never appear in the error."""
    match = _LOCKFILE.match(text.strip())
    port = int(match["port"]) if match else 0
    if match is None or not 1 <= port <= 65535:  # noqa: PLR2004 (TCP port range)
        raise InvalidPayloadError("LCU", "the lockfile is malformed")
    return Lockfile(port=port, password=match["password"])


def read_lockfile(path: Path) -> Lockfile | None:
    """The lockfile's contents, or None when the client is not running (no file)."""
    try:
        with path.open("rb") as file:
            raw = file.read(_MAX_BYTES + 1)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SourceUnavailableError("LCU", f"cannot read the lockfile ({exc.strerror})") from exc
    if len(raw) > _MAX_BYTES:
        raise InvalidPayloadError("LCU", "the lockfile is malformed")
    return parse_lockfile(raw.decode("utf-8", errors="replace"))
