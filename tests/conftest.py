"""Shared fixtures. Tests never read the developer's `.env` or real data directories."""

import os
from pathlib import Path

import pytest
from hypothesis import settings as hypothesis_settings

from wardlight.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[1]

# Property tests are deterministic in CI and explore new cases locally (docs/TESTING.md).
hypothesis_settings.register_profile("ci", derandomize=True, deadline=None)
if os.environ.get("CI"):
    hypothesis_settings.load_profile("ci")


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove WARDLIGHT_* variables so the host environment cannot change test results."""
    for name in list(os.environ):
        if name.startswith("WARDLIGHT_"):
            monkeypatch.delenv(name)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings that ignore `.env` and use a temporary data directory."""
    return Settings(_env_file=None, data_dir=tmp_path / "data")
