"""Wardlight: self-hosted AI coach for League of Legends."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("wardlight")
except PackageNotFoundError:  # running from a source tree without installed metadata
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]
