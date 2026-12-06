"""Ports the doctor and the runtime metrics need (adapters: `adapters/outbound/system/`, `llm/`)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from wardlight.domain.doctor import RouteResult


@dataclass(frozen=True, slots=True)
class ProcessFigures:
    """This process's CPU use (percent of one core) and resident memory."""

    cpu_percent: float
    rss_bytes: int


class HostInfo(Protocol):
    """The machine the backend runs on."""

    def free_bytes(self, path: Path) -> int:
        """Free space on the disk that holds `path`."""
        ...

    def file_bytes(self, path: Path) -> int:
        """Size of a file, 0 when it does not exist."""
        ...

    def process(self) -> ProcessFigures:
        """CPU and memory of this process."""
        ...


class NetworkProbe(Protocol):
    """TCP connection attempts to the hosts the game may answer on."""

    def candidates(self) -> list[str]:
        """Hosts worth trying, in order."""
        ...

    async def connect(self, host: str, port: int) -> RouteResult:
        """Open and close one TCP connection."""
        ...


class LocalModels(Protocol):
    """A local model server (Ollama)."""

    @property
    def base_url(self) -> str:
        """Where it is expected."""
        ...

    async def installed(self) -> list[str]:
        """Names of the installed models (`SourceUnavailableError` when it does not answer)."""
        ...


class ClientLockfile(Protocol):
    """Where the League client announces itself."""

    @property
    def lockfile(self) -> Path:
        """The lockfile path in use."""
        ...

    def lockfile_port(self) -> int | None:
        """The client's port, or None when the lockfile is missing or unreadable."""
        ...
