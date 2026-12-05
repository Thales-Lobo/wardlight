"""Raw Riot API responses as gzip JSON files: `<data>/raw/<match_id>/<kind>.json.gz`."""

import gzip
import json
import re
from collections.abc import Mapping
from pathlib import Path

from wardlight.application.ports.storage import JsonValue
from wardlight.domain.errors import NotFoundError, WardlightError

_SAFE_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
RAW_DIR = "raw"


class UnsafePathError(WardlightError):
    """A name or path that would leave the raw store directory."""


class GzipJsonRawStore:
    """Raw responses under the data directory, compressed."""

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir.resolve()
        self._root = self._data_dir / RAW_DIR

    def save(self, match_id: str, kind: str, payload: Mapping[str, JsonValue]) -> str:
        """Write `payload`; returns its path relative to the data directory."""
        for name in (match_id, kind):
            if not _SAFE_NAME.match(name):
                raise UnsafePathError(f"unsafe name: {name!r}")
        target = self._root / match_id / f"{kind}.json.gz"
        target.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(gzip.compress(data, mtime=0))
        temporary.replace(target)
        return target.relative_to(self._data_dir).as_posix()

    def load(self, relative_path: str) -> Mapping[str, JsonValue]:
        """Read a payload saved by `save`."""
        target = (self._data_dir / relative_path).resolve()
        if not target.is_relative_to(self._root):
            raise UnsafePathError(f"path outside the raw store: {relative_path!r}")
        if not target.is_file():
            raise NotFoundError(f"no raw response at {relative_path}")
        loaded: Mapping[str, JsonValue] = json.loads(gzip.decompress(target.read_bytes()))
        return loaded
