"""Champion select as the player sees it (docs/SPEC.md §5.2, docs/RIOT_POLICY.md rule 7).

Built only from an allow-list of fields of the LCU session. There is no field for any player's
identity (names, PUUIDs, summoner IDs): other players' identities cannot reach the rest of the app,
and enemies carry only what the client shows about them (their locked champion).
"""

from dataclasses import dataclass
from enum import StrEnum


class Position(StrEnum):
    """Assigned position, as the LCU names it (empty in modes without positions)."""

    TOP = "top"
    JUNGLE = "jungle"
    MIDDLE = "middle"
    BOTTOM = "bottom"
    UTILITY = "utility"


class SelectStage(StrEnum):
    """Stage of champion select (the session timer's phase)."""

    PLANNING = "PLANNING"
    BAN_PICK = "BAN_PICK"
    FINALIZATION = "FINALIZATION"
    GAME_STARTING = "GAME_STARTING"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class Ally:
    """A player on the local player's team (the local player included)."""

    cell_id: int
    champion_id: int | None
    """Locked or hovered champion; None while nothing is selected."""
    intent_champion_id: int | None
    """Champion declared during planning; None when not declared."""
    position: Position | None
    spell_ids: tuple[int, int] | None
    """Summoner spells shown in the client; None until both are set."""


@dataclass(frozen=True, slots=True)
class Enemy:
    """A player on the other team: only the champion, once the client shows it."""

    cell_id: int
    champion_id: int | None


@dataclass(frozen=True, slots=True)
class ChampSelect:
    """One snapshot of champion select."""

    game_id: int | None
    stage: SelectStage
    local_cell_id: int
    allies: tuple[Ally, ...]
    enemies: tuple[Enemy, ...]
    bans: tuple[int, ...]
    """Champions banned by either team, as the client shows them."""

    @property
    def me(self) -> Ally | None:
        """The local player, if present in the session."""
        return next((ally for ally in self.allies if ally.cell_id == self.local_cell_id), None)
