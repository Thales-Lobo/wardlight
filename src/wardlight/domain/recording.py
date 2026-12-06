"""Recorded games: what a recording holds and how it is replayed (ADR 0007, ARCHITECTURE §12).

A recording is a header, raw samples of the game sources with their time offset, and a footer.
Samples are raw responses (the League client's only through its allow-list of fields), so a
recording replays through the same mapping as a real game and stays valid when the models change.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from wardlight.domain.errors import WardlightError

FORMAT = "wardlight.recording"
VERSION = 1
LCU_PHASE = "gameflow-phase"
LCU_SESSION = "champ-select-session"
LIVE_ALL_GAME_DATA = "allgamedata"
LIVE_SPEC = "openapi"
"""The game's own OpenAPI spec, captured once per recording for the contract tests."""


class SampleSource(StrEnum):
    """Which game source answered."""

    LCU = "lcu"
    LIVE_CLIENT = "live_client"


@dataclass(frozen=True, slots=True)
class Sample:
    """One answer of a source: its data, or None with the reason there was none."""

    t: float
    """Seconds since the recording started."""
    source: SampleSource
    endpoint: str
    data: object | None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class RecordingHeader:
    """First line of a recording."""

    created_at: datetime
    app_version: str
    poll_interval_s: float
    anonymized: bool = False
    game_version: str | None = None


class ReplaySpeed(StrEnum):
    """How fast a replay runs: real time, ten times faster, or one poll per sample."""

    REAL_TIME = "1x"
    TEN_TIMES = "10x"
    INSTANT = "instant"

    @property
    def factor(self) -> float | None:
        """Replay seconds per real second; None for instant."""
        return {ReplaySpeed.REAL_TIME: 1.0, ReplaySpeed.TEN_TIMES: 10.0}.get(self)


class RecordingFormatError(WardlightError):
    """A file that is not a recording this version can read. The message says why."""
