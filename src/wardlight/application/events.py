"""Events of the game lifecycle (docs/ARCHITECTURE.md §5). Frozen; features subscribe to them."""

from dataclasses import dataclass
from datetime import datetime
from typing import Final

from wardlight.domain.champ_select import ChampSelect
from wardlight.domain.lifecycle import GamePhase
from wardlight.domain.live_game import LiveSnapshot


@dataclass(frozen=True, slots=True)
class PhaseChanged:
    """The lifecycle phase changed."""

    previous: GamePhase
    current: GamePhase
    at: datetime


@dataclass(frozen=True, slots=True)
class ChampSelectUpdated:
    """Champion select changed (published while in champion select, once per change)."""

    session: ChampSelect
    at: datetime


@dataclass(frozen=True, slots=True)
class GameStarted:
    """A game began (the Live Client clock started)."""

    at: datetime


@dataclass(frozen=True, slots=True)
class GameEnded:
    """The game that started is over (post-game or back to the client)."""

    at: datetime
    game_time_s: float | None


@dataclass(frozen=True, slots=True)
class LiveTick:
    """One snapshot of the running game, published every poll while in game."""

    snapshot: LiveSnapshot
    at: datetime


Event = PhaseChanged | ChampSelectUpdated | GameStarted | LiveTick | GameEnded

SNAPSHOT_EVENTS: Final[frozenset[type[Event]]] = frozenset({LiveTick})
"""Each one supersedes the last: a subscriber that falls behind skips to the newest."""
