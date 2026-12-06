"""Disk space, this process's CPU and memory, and file sizes (psutil, shutil)."""

import shutil
from pathlib import Path

import psutil

from wardlight.application.ports.system import ProcessFigures


class Host:
    """`HostInfo` for the machine the backend runs on."""

    def __init__(self) -> None:
        self._process = psutil.Process()
        self._process.cpu_percent(interval=None)  # starts the CPU measurement window

    def free_bytes(self, path: Path) -> int:
        """Free space on the disk that holds `path` (its nearest existing parent)."""
        existing = next((p for p in (path, *path.parents) if p.exists()), Path.cwd())
        return shutil.disk_usage(existing).free

    def file_bytes(self, path: Path) -> int:
        """Size of a file, 0 when it does not exist."""
        return path.stat().st_size if path.is_file() else 0

    def process(self) -> ProcessFigures:
        """CPU use since the last call (percent of one core) and resident memory."""
        with self._process.oneshot():
            cpu = self._process.cpu_percent(interval=None)
            memory = self._process.memory_info().rss
        return ProcessFigures(cpu_percent=cpu, rss_bytes=memory)
