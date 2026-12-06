"""A running game as the Live Client Data API shows it (docs/SPEC.md §5.1, docs/RIOT_POLICY.md).

Only what the player can see in game: the scoreboard (champion, level, items, scores, summoner
spells, death timers), the announced events and the game clock, plus the player's own gold, ability
levels and runes. No positions, wards or vision: the API does not provide them.

Players are slots, never names. The adapter maps every name to a slot at the edge, including the
names inside events, so no player identity reaches the rest of the app.
"""

from dataclasses import dataclass
from enum import StrEnum

from wardlight.domain.champ_select import Position

GAME_END = "GameEnd"
"""Kind of the event the game announces when a nexus falls."""


class Team(StrEnum):
    """Side of the map, as the game names it: ORDER is blue, CHAOS is red."""

    ORDER = "ORDER"
    CHAOS = "CHAOS"


@dataclass(frozen=True, slots=True)
class Scores:
    """A player's scoreboard line."""

    kills: int
    deaths: int
    assists: int
    creep_score: int
    ward_score: float


@dataclass(frozen=True, slots=True)
class ItemSlot:
    """An item in a player's inventory."""

    item_id: int
    slot: int
    count: int


@dataclass(frozen=True, slots=True)
class Runes:
    """The runes the scoreboard shows: keystone and the two trees (None when not reported)."""

    keystone_id: int | None
    primary_tree_id: int | None
    secondary_tree_id: int | None


@dataclass(frozen=True, slots=True)
class Player:
    """One player on the scoreboard."""

    slot: int
    """1, 2, 3… in the order the game lists players (stable for the whole game)."""
    team: Team | None
    champion_key: str | None
    """Data Dragon champion id (`MonkeyKing`), from the game's raw champion name."""
    position: Position | None
    level: int
    is_bot: bool
    is_dead: bool
    respawn_s: float
    """Seconds until respawn, as the scoreboard shows it (0 while alive)."""
    items: tuple[ItemSlot, ...]
    scores: Scores
    spell_keys: tuple[str | None, str | None]
    """Data Dragon summoner spell ids (`SummonerFlash`), as the scoreboard shows them."""
    runes: Runes


@dataclass(frozen=True, slots=True)
class ActivePlayer:
    """The player using this computer: what only they can see about themselves."""

    slot: int | None
    """Their slot among the players, or None when it cannot be told (spectating)."""
    level: int
    gold: float
    ability_levels: tuple[int, int, int, int]
    """Q, W, E and R."""
    rune_ids: tuple[int, ...]
    stat_rune_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class GameEvent:
    """An event the game announced (kill, objective, turret…), with players as slots."""

    event_id: int
    kind: str
    """The game's event name: `ChampionKill`, `DragonKill`, `GameEnd`…"""
    time_s: float
    killer_slot: int | None = None
    """The player credited (killer, acer or first blood); None when it was not a player."""
    victim_slot: int | None = None
    assister_slots: tuple[int, ...] = ()
    team: Team | None = None
    """The acing team, for `Ace`."""
    detail: str | None = None
    """Dragon type, turret or inhibitor id, or the result (`Win`/`Lose`) of `GameEnd`."""
    stolen: bool = False
    kill_streak: int | None = None


@dataclass(frozen=True, slots=True)
class LiveSnapshot:
    """One poll of a running game."""

    game_time_s: float
    game_mode: str
    map_number: int
    me: ActivePlayer | None
    """None while spectating."""
    players: tuple[Player, ...]
    events: tuple[GameEvent, ...]

    @property
    def game_ended(self) -> bool:
        """The game announced its end (a nexus fell); the end screen may still be showing."""
        return any(event.kind == GAME_END for event in self.events)

    def player(self, slot: int | None) -> Player | None:
        """The player in this slot, if any."""
        return next((player for player in self.players if player.slot == slot), None)
