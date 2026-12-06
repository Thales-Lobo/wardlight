"""Ports for recording and replaying games (adapters: `adapters/outbound/recording/`, ADR 0007)."""

from pathlib import Path
from typing import Protocol

from wardlight.application.ports.game import LeagueClientSource, LiveGameSource
from wardlight.domain.recording import RecordingHeader, ReplaySpeed, Sample, SampleSource


class SampleSink(Protocol):
    """Where the game adapters send what they read, while recording is on."""

    @property
    def active(self) -> bool:
        """Whether samples are wanted (adapters skip the work otherwise)."""
        ...

    def record(
        self, source: SampleSource, endpoint: str, data: object | None, error: str | None = None
    ) -> None:
        """One answer of a source (raw, or None with the reason there was none)."""
        ...


class RecordingFile(Protocol):
    """A recording being written."""

    @property
    def file_name(self) -> str:
        """Its name in the recordings folder."""
        ...

    def write(self, sample: Sample) -> None:
        """Append one sample."""
        ...

    def close(self, duration_s: float) -> int:
        """Write the footer and close; returns the file size in bytes."""
        ...


class Replay(LeagueClientSource, LiveGameSource, Protocol):
    """Both game sources, answering from a recording at the replay clock."""

    @property
    def position_s(self) -> float:
        """Where the replay clock is."""
        ...

    @property
    def duration_s(self) -> float:
        """The recording's length."""
        ...

    @property
    def finished(self) -> bool:
        """The clock reached the end of the recording."""
        ...


class RecordingFiles(Protocol):
    """The recordings folder in the data directory."""

    def create(self, header: RecordingHeader) -> RecordingFile:
        """Start a new recording file."""
        ...

    def open_replay(self, path: Path, speed: ReplaySpeed) -> Replay:
        """Load a recording for replay (`RecordingFormatError` if it cannot be read)."""
        ...

    def path_of(self, file_name: str) -> Path:
        """The file of an indexed recording (`ValueError` for names that are not plain names)."""
        ...

    def anonymize(self, file_name: str) -> tuple[str, int]:
        """Write an anonymized copy; returns its file name and size in bytes."""
        ...

    def delete(self, file_name: str) -> None:
        """Remove a recording file (missing files are ignored)."""
        ...
