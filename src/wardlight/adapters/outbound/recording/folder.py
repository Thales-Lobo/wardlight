"""The recordings folder in the data directory (`<data>/recordings/`, ADR 0007)."""

import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Final

from wardlight.adapters.outbound.recording.anonymize import anonymize_recording
from wardlight.adapters.outbound.recording.files import GzipRecordingFile, read_recording
from wardlight.adapters.outbound.recording.replay import ReplaySources
from wardlight.domain.recording import RecordingHeader, ReplaySpeed

RECORDINGS_DIR: Final = "recordings"
SUFFIX: Final = ".jsonl.gz"
ANONYMIZED_SUFFIX: Final = ".anonymized.jsonl.gz"
_FILE_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,96}\.jsonl\.gz$")


class RecordingFolder:
    """`RecordingFiles` over a folder: plain file names only, never paths."""

    def __init__(self, data_dir: Path, clock: Callable[[], float] = time.monotonic) -> None:
        self._root = data_dir / RECORDINGS_DIR
        self._clock = clock

    def create(self, header: RecordingHeader) -> GzipRecordingFile:
        """Start `wardlight-<UTC time>.jsonl.gz` (a counter is added if that name exists)."""
        self._root.mkdir(parents=True, exist_ok=True)
        stem = f"wardlight-{header.created_at.strftime('%Y%m%d-%H%M%S')}"
        path, number = self._root / f"{stem}{SUFFIX}", 1
        while path.exists():
            number += 1
            path = self._root / f"{stem}-{number}{SUFFIX}"
        return GzipRecordingFile(path, header)

    def open_replay(self, path: Path, speed: ReplaySpeed) -> ReplaySources:
        """Load a recording for replay."""
        _, samples = read_recording(path)
        return ReplaySources(samples, speed, self._clock)

    def path_of(self, file_name: str) -> Path:
        """The file of a recording in this folder."""
        if not _FILE_NAME.match(file_name) or ".." in file_name:
            raise ValueError("not a recording file name")
        return self._root / file_name

    def anonymize(self, file_name: str) -> tuple[str, int]:
        """Write `<name>.anonymized.jsonl.gz` next to the recording."""
        source = self.path_of(file_name)
        target = source.with_name(source.name.removesuffix(SUFFIX) + ANONYMIZED_SUFFIX)
        return target.name, anonymize_recording(source, target)

    def delete(self, file_name: str) -> None:
        """Remove a recording file (missing files are ignored)."""
        self.path_of(file_name).unlink(missing_ok=True)
