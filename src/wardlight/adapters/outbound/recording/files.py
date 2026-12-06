"""Recording files: gzip JSON Lines, version 1 (docs/ARCHITECTURE.md §12, ADR 0007).

The reader is strict about what it accepts (a recording may come from someone else): it checks the
format and major version first, bounds line length, sample count and decompressed size, and refuses
anything that is not a header, a sample or a footer.
"""

import gzip
import io
import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import IO, Final

from wardlight.domain.recording import (
    FORMAT,
    VERSION,
    RecordingFormatError,
    RecordingHeader,
    Sample,
    SampleSource,
)

MAX_LINE_BYTES: Final = 8 * 1024 * 1024
MAX_TOTAL_BYTES: Final = 2 * 1024 * 1024 * 1024
MAX_SAMPLES: Final = 200_000
_ENDPOINT_LENGTH = 64
_OK = 200


def header_line(header: RecordingHeader) -> dict[str, object]:
    """The header as written."""
    return {
        "type": "header",
        "format": FORMAT,
        "version": VERSION,
        "created_at": header.created_at.isoformat(),
        "app_version": header.app_version,
        "game_version": header.game_version,
        "anonymized": header.anonymized,
        "poll_interval_s": header.poll_interval_s,
    }


def sample_line(sample: Sample) -> dict[str, object]:
    """A sample as written (`status` is 200 when there is data, null otherwise)."""
    line: dict[str, object] = {
        "type": "sample",
        "t": round(sample.t, 3),
        "source": sample.source.value,
        "endpoint": sample.endpoint,
        "status": _OK if sample.data is not None else None,
        "data": sample.data,
    }
    if sample.error is not None:
        line["error"] = sample.error
    return line


def footer_line(duration_s: float, samples: int) -> dict[str, object]:
    """The footer as written."""
    return {"type": "footer", "t": round(duration_s, 3), "samples": samples}


def _dumps(line: dict[str, object]) -> str:
    return json.dumps(line, separators=(",", ":"), ensure_ascii=False) + "\n"


class GzipRecordingFile:
    """A recording being written. Lines go out as they come; `close` writes the footer."""

    def __init__(self, path: Path, header: RecordingHeader) -> None:
        self.path = path
        # No file name and no timestamp in the gzip header: the same samples give the same bytes.
        self._raw = path.open("wb")
        compressed = gzip.GzipFile("", "wb", compresslevel=6, fileobj=self._raw, mtime=0)
        self._file: IO[str] = io.TextIOWrapper(compressed, encoding="utf-8", newline="\n")
        self._file.write(_dumps(header_line(header)))
        self._samples = 0

    @property
    def file_name(self) -> str:
        """Its name in the recordings folder."""
        return self.path.name

    def write(self, sample: Sample) -> None:
        """Append one sample."""
        self._file.write(_dumps(sample_line(sample)))
        self._samples += 1

    def close(self, duration_s: float) -> int:
        """Write the footer and close; returns the file size in bytes."""
        self._file.write(_dumps(footer_line(duration_s, self._samples)))
        self._file.close()
        self._raw.close()
        return self.path.stat().st_size


def _lines(path: Path) -> Iterator[dict[str, object]]:
    total = 0
    with gzip.open(path, "rb") as raw:
        while line := raw.readline(MAX_LINE_BYTES + 1):
            total += len(line)
            if len(line) > MAX_LINE_BYTES or total > MAX_TOTAL_BYTES:
                raise RecordingFormatError("the recording is too large")
            try:
                parsed = json.loads(line)
            except ValueError:
                raise RecordingFormatError("a line is not JSON") from None
            if not isinstance(parsed, dict):
                raise RecordingFormatError("a line is not a JSON object")
            yield parsed


def parse_header(line: dict[str, object]) -> RecordingHeader:
    """The header, if this version can read the recording."""
    if line.get("type") != "header" or line.get("format") != FORMAT:
        raise RecordingFormatError("not a Wardlight recording")
    version = line.get("version")
    if version != VERSION:
        raise RecordingFormatError(
            f"recording format version {version!r} is not supported (this app reads {VERSION})"
        )
    try:
        created_at = datetime.fromisoformat(str(line["created_at"]))
        interval = float(str(line.get("poll_interval_s", 1.0)))
    except KeyError, ValueError:
        raise RecordingFormatError("the header is incomplete") from None
    game_version = line.get("game_version")
    return RecordingHeader(
        created_at=created_at,
        app_version=str(line.get("app_version", "")),
        poll_interval_s=interval,
        anonymized=line.get("anonymized") is True,
        game_version=game_version if isinstance(game_version, str) else None,
    )


def parse_sample(line: dict[str, object]) -> Sample:
    """One sample line."""
    t, source, endpoint, error = (line.get(k) for k in ("t", "source", "endpoint", "error"))
    if not isinstance(t, int | float) or t < 0 or source not in SampleSource:
        raise RecordingFormatError("a sample has no valid time or source")
    if not isinstance(endpoint, str) or not 0 < len(endpoint) <= _ENDPOINT_LENGTH:
        raise RecordingFormatError("a sample has no valid endpoint")
    return Sample(
        t=float(t),
        source=SampleSource(str(source)),
        endpoint=endpoint,
        data=line.get("data"),
        error=error if isinstance(error, str) else None,
    )


def read_recording(path: Path) -> tuple[RecordingHeader, Iterator[Sample]]:
    """The header, then the samples as they are read (the footer is optional: a crash loses it)."""
    lines = _lines(path)
    try:
        header = parse_header(next(lines))
    except StopIteration:
        raise RecordingFormatError("the recording is empty") from None
    except OSError, EOFError:
        raise RecordingFormatError("not a gzip file") from None
    return header, _samples(lines)


def _samples(lines: Iterator[dict[str, object]]) -> Iterator[Sample]:
    count = 0
    try:
        for line in lines:
            kind = line.get("type")
            if kind == "footer":
                return
            if kind != "sample":
                raise RecordingFormatError(f"unexpected line type {str(kind)[:16]!r}")
            count += 1
            if count > MAX_SAMPLES:
                raise RecordingFormatError("the recording has too many samples")
            yield parse_sample(line)
    except OSError, EOFError:  # a truncated file: keep what was read
        return
