"""Game lifecycle as a pure transition function (docs/ARCHITECTURE.md §4).

The League client (LCU) gameflow phase is the primary source; when the client cannot be reached, the
Live Client Data API alone drives IDLE ↔ IN_GAME → POST_GAME.
"""

from dataclasses import dataclass
from enum import StrEnum

POST_GAME_TIMEOUT_S = 600.0
_LOBBY = frozenset({"Lobby", "Matchmaking", "ReadyCheck"})
_HOME = frozenset({"None"})
_LOADING = frozenset({"GameStart", "InProgress", "Reconnect"})
_POST_GAME = frozenset({"WaitingForStats", "PreEndOfGame", "EndOfGame"})


class GamePhase(StrEnum):
    """Where the player is, from the app's point of view."""

    IDLE = "idle"
    CHAMP_SELECT = "champ_select"
    LOADING = "loading"
    IN_GAME = "in_game"
    POST_GAME = "post_game"


@dataclass(frozen=True, slots=True)
class Observation:
    """One poll of the sources.

    `client_phase` is the LCU gameflow phase, or None when the client is not reachable.
    `game_time_s` is the Live Client game clock, or None when no game answers.
    """

    client_phase: str | None
    game_time_s: float | None

    @property
    def game_running(self) -> bool:
        """The Live Client answers with a game clock past zero."""
        return self.game_time_s is not None and self.game_time_s > 0


def next_phase(current: GamePhase, observation: Observation, seconds_in_phase: float) -> GamePhase:
    """The phase after `observation`, given the current one and how long it has lasted."""
    if observation.game_running:
        return GamePhase.IN_GAME
    if observation.client_phase is None:
        return _without_client(current, seconds_in_phase)
    return _from_client(current, observation.client_phase, seconds_in_phase)


def _without_client(current: GamePhase, seconds_in_phase: float) -> GamePhase:
    if current is GamePhase.IN_GAME:
        return GamePhase.POST_GAME
    if current is GamePhase.POST_GAME and seconds_in_phase < POST_GAME_TIMEOUT_S:
        return GamePhase.POST_GAME
    return GamePhase.IDLE


def _from_client(current: GamePhase, client_phase: str, seconds_in_phase: float) -> GamePhase:
    if client_phase == "ChampSelect":
        return GamePhase.CHAMP_SELECT
    if client_phase in _LOADING:
        return GamePhase.LOADING
    if client_phase in _POST_GAME:
        return GamePhase.POST_GAME
    if client_phase in _HOME and current is GamePhase.POST_GAME:
        return _without_client(current, seconds_in_phase)
    if client_phase in _LOBBY | _HOME:
        return GamePhase.IDLE
    return current  # a phase this version does not know: keep the last one
