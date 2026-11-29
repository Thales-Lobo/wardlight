"""Typed settings, read once at startup from `WARDLIGHT_*` environment variables (and `.env`).

Secrets are not settings: API keys come from the secret store (see docs/ARCHITECTURE.md §9).
Every variable is documented in `.env.example`.
"""

import sys
from enum import StrEnum
from pathlib import Path
from typing import Literal, Self

import platformdirs
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_NAME = "wardlight"
_SOURCE_ROOT = Path(__file__).resolve().parents[2]
DESKTOP_ORIGINS = ("http://tauri.localhost", "https://tauri.localhost", "tauri://localhost")


class Runtime(StrEnum):
    """Where the backend runs. Selects defaults such as CORS for the desktop webview."""

    NATIVE = "native"
    DOCKER = "docker"
    DESKTOP = "desktop"


def bundle_root() -> Path:
    """Directory with bundled resources: the PyInstaller bundle, or the source checkout."""
    bundled = getattr(sys, "_MEIPASS", None)
    return Path(bundled) if bundled else _SOURCE_ROOT


def default_data_dir() -> Path:
    """Platform user-data directory used in native mode."""
    return platformdirs.user_data_path(APP_NAME, appauthor=False)


def default_riot_ca_path() -> Path:
    """Riot's root certificate shipped with the app (certs/riotgames.pem)."""
    return bundle_root() / "certs" / "riotgames.pem"


class Settings(BaseSettings):
    """All non-secret configuration of the backend."""

    model_config = SettingsConfigDict(
        env_prefix="WARDLIGHT_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # `WARDLIGHT_API_TOKEN=` in .env means unset, never an empty token
        extra="ignore",
    )

    runtime: Runtime = Runtime.NATIVE
    data_dir: Path = Field(default_factory=default_data_dir)
    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=0, le=65535)
    api_token: SecretStr | None = None
    lan_access: bool = False
    allowed_hosts: list[str] = Field(default_factory=lambda: ["127.0.0.1", "localhost", "::1"])
    public_origins: list[str] = Field(default_factory=list)
    web_dist: Path | None = None
    riot_ca_path: Path = Field(default_factory=default_riot_ca_path)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["console", "json"] = "console"
    metrics_enabled: bool = False

    @model_validator(mode="after")
    def _lan_needs_token(self) -> Self:
        if self.lan_access and self.api_token is None:
            raise ValueError("WARDLIGHT_LAN_ACCESS=true requires WARDLIGHT_API_TOKEN")
        return self

    @property
    def log_dir(self) -> Path:
        """Directory for rotating log files."""
        return self.data_dir / "logs"

    def resolved_web_dist(self) -> Path | None:
        """Built web assets to serve, if any (explicit setting, else `web/dist` when built)."""
        candidate = self.web_dist or bundle_root() / "web" / "dist"
        return candidate if (candidate / "index.html").is_file() else None

    def browser_origins(self) -> list[str]:
        """Origins allowed to make state-changing requests from a browser."""
        if self.public_origins:
            return list(self.public_origins)
        return [f"http://{host}:{self.port}" for host in ("127.0.0.1", "localhost")]
