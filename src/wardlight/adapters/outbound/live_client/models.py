"""`allgamedata` read through an allow-list of fields and mapped to a name-free snapshot.

The payload holds `activePlayer` (the player's own stats, gold, abilities and runes), `allPlayers`
(the scoreboard), `events` and `gameData`; each model below declares the only fields it reads.
Player names (Riot ID, game name, summoner name) are untrusted text chosen by other players: they
are read only to tell which slot an event or the active player refers to, kept out of reprs and
errors, and never leave this module (docs/RIOT_POLICY.md rule 7).

Categorical values the game may extend (positions, teams, event kinds) degrade to None or drop the
one event instead of failing the whole snapshot, so a new game mode never hides a running game.
"""

import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, OnErrorOmit, ValidationError

from wardlight.domain.champ_select import Position
from wardlight.domain.errors import InvalidPayloadError
from wardlight.domain.live_game import (
    ActivePlayer,
    GameEvent,
    ItemSlot,
    LiveSnapshot,
    Player,
    Runes,
    Scores,
    Team,
)

SOURCE = "Live Client"
_MAX_PLAYERS = 20
_MAX_EVENTS = 5000
_MAX_ITEMS = 16
_MAX_RUNES = 16
_NAME_LENGTH = 64
_Count = Annotated[int, Field(ge=0, le=100_000)]
_Id = Annotated[int, Field(ge=0, le=10_000_000)]
_Seconds = Annotated[float, Field(ge=0, le=86_400)]
_Name = Annotated[str, Field(max_length=_NAME_LENGTH)]
_CHAMPION = re.compile(r"^game_character_displayname_([A-Za-z0-9]{1,32})$")
_SPELL = re.compile(r"^GeneratedTip_SummonerSpell_([A-Za-z0-9]{1,48})_DisplayName$")
_DETAIL = re.compile(r"^[A-Za-z0-9_]{1,48}$")


class _Read(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, hide_input_in_errors=True)


class _Named(_Read):
    """Fields that name a player: used only to find their slot."""

    riot_id: _Name = Field(default="", alias="riotId", repr=False)
    game_name: _Name = Field(default="", alias="riotIdGameName", repr=False)
    summoner_name: _Name = Field(default="", alias="summonerName", repr=False)


class _Scores(_Read):
    kills: _Count = 0
    deaths: _Count = 0
    assists: _Count = 0
    creep_score: _Count = Field(default=0, alias="creepScore")
    ward_score: float = Field(default=0.0, alias="wardScore", ge=0, le=100_000)


class _Item(_Read):
    item_id: _Id = Field(alias="itemID")
    slot: int = Field(default=0, ge=0, le=_MAX_ITEMS)
    count: _Count = 1


class _Rune(_Read):
    id: _Id


class _Runes(_Read):
    keystone: _Rune | None = None
    primary_tree: _Rune | None = Field(default=None, alias="primaryRuneTree")
    secondary_tree: _Rune | None = Field(default=None, alias="secondaryRuneTree")


class _Spell(_Read):
    raw_name: str = Field(default="", alias="rawDisplayName", max_length=128)


class _Spells(_Read):
    first: _Spell = Field(default_factory=_Spell, alias="summonerSpellOne")
    second: _Spell = Field(default_factory=_Spell, alias="summonerSpellTwo")


class _Player(_Named):
    raw_champion: str = Field(default="", alias="rawChampionName", max_length=128)
    team: str = Field(default="", max_length=16)
    position: str = Field(default="", max_length=16)
    level: int = Field(default=1, ge=0, le=100)
    is_bot: bool = Field(default=False, alias="isBot")
    is_dead: bool = Field(default=False, alias="isDead")
    respawn_timer: float = Field(default=0.0, alias="respawnTimer", ge=-1, le=10_000)
    items: list[_Item] = Field(default_factory=list, max_length=_MAX_ITEMS)
    scores: _Scores = Field(default_factory=_Scores)
    spells: _Spells = Field(default_factory=_Spells, alias="summonerSpells")
    runes: _Runes = Field(default_factory=_Runes)


class _Ability(_Read):
    level: int = Field(default=0, alias="abilityLevel", ge=0, le=10)


class _Abilities(_Read):
    q: _Ability = Field(default_factory=_Ability, alias="Q")
    w: _Ability = Field(default_factory=_Ability, alias="W")
    e: _Ability = Field(default_factory=_Ability, alias="E")
    r: _Ability = Field(default_factory=_Ability, alias="R")


class _FullRunes(_Read):
    general: list[_Rune] = Field(default_factory=list, alias="generalRunes", max_length=_MAX_RUNES)
    stats: list[_Rune] = Field(default_factory=list, alias="statRunes", max_length=_MAX_RUNES)


class _ActivePlayer(_Named):
    """Absent fields mean spectator mode (the game answers with an `error` object instead)."""

    level: int | None = Field(default=None, ge=0, le=100)
    gold: float | None = Field(default=None, alias="currentGold", ge=0, le=1_000_000)
    abilities: _Abilities = Field(default_factory=_Abilities)
    full_runes: _FullRunes = Field(default_factory=_FullRunes, alias="fullRunes")


class _Event(_Read):
    event_id: _Id = Field(alias="EventID")
    kind: str = Field(alias="EventName", pattern=r"^[A-Za-z]{1,40}$")
    time: _Seconds = Field(alias="EventTime")
    killer: _Name = Field(default="", alias="KillerName", repr=False)
    victim: _Name = Field(default="", alias="VictimName", repr=False)
    acer: _Name = Field(default="", alias="Acer", repr=False)
    recipient: _Name = Field(default="", alias="Recipient", repr=False)
    assisters: list[_Name] = Field(
        default_factory=list, alias="Assisters", max_length=_MAX_PLAYERS, repr=False
    )
    acing_team: str = Field(default="", alias="AcingTeam", max_length=16)
    dragon_type: str = Field(default="", alias="DragonType", max_length=64)
    turret: str = Field(default="", alias="TurretKilled", max_length=64)
    inhibitor: str = Field(default="", alias="InhibKilled", max_length=64)
    result: str = Field(default="", alias="Result", max_length=16)
    stolen: bool | Annotated[str, Field(max_length=8)] = Field(default=False, alias="Stolen")
    kill_streak: int | None = Field(default=None, alias="KillStreak", ge=0, le=100)


class _Events(_Read):
    events: list[OnErrorOmit[_Event]] = Field(
        default_factory=list, alias="Events", max_length=_MAX_EVENTS
    )


class _GameData(_Read):
    game_time: _Seconds = Field(alias="gameTime")
    game_mode: str = Field(default="", alias="gameMode", pattern=r"^[A-Za-z0-9_]{0,32}$")
    map_number: int = Field(default=0, alias="mapNumber", ge=0, le=10_000)


class _AllGameData(_Read):
    active_player: _ActivePlayer = Field(default_factory=_ActivePlayer, alias="activePlayer")
    players: list[_Player] = Field(
        default_factory=list, alias="allPlayers", max_length=_MAX_PLAYERS
    )
    events: _Events = Field(default_factory=_Events)
    game_data: _GameData = Field(alias="gameData")


class _Roster:
    """Player names to slots. Full names first; a bare game name only when it is unique."""

    def __init__(self, players: list[_Player]) -> None:
        self._full: dict[str, int] = {}
        short: dict[str, list[int]] = {}
        for slot, player in enumerate(players, start=1):
            for name in (player.riot_id, player.summoner_name):
                if name:
                    self._full.setdefault(name, slot)
            if player.game_name:
                short.setdefault(player.game_name, []).append(slot)
        self._short = {name: slots[0] for name, slots in short.items() if len(slots) == 1}

    def slot(self, *names: str) -> int | None:
        """The slot of the first name that is a player's, if any."""
        for name in names:
            if found := self._full.get(name) or self._short.get(name):
                return found
        return None


def _match(pattern: re.Pattern[str], text: str) -> str | None:
    found = pattern.match(text)
    return found.group(1) if found else None


def _team(text: str) -> Team | None:
    return Team(text) if text in Team else None


def _position(text: str) -> Position | None:
    lowered = text.lower()
    return Position(lowered) if lowered in Position else None


def _rune(rune: _Rune | None) -> int | None:
    return rune.id if rune is not None and rune.id > 0 else None


def _player(slot: int, player: _Player) -> Player:
    return Player(
        slot=slot,
        team=_team(player.team),
        champion_key=_match(_CHAMPION, player.raw_champion),
        position=_position(player.position),
        level=player.level,
        is_bot=player.is_bot,
        is_dead=player.is_dead,
        respawn_s=max(player.respawn_timer, 0.0) if player.is_dead else 0.0,
        items=tuple(ItemSlot(item.item_id, item.slot, item.count) for item in player.items),
        scores=Scores(
            kills=player.scores.kills,
            deaths=player.scores.deaths,
            assists=player.scores.assists,
            creep_score=player.scores.creep_score,
            ward_score=player.scores.ward_score,
        ),
        spell_keys=(
            _match(_SPELL, player.spells.first.raw_name),
            _match(_SPELL, player.spells.second.raw_name),
        ),
        runes=Runes(
            keystone_id=_rune(player.runes.keystone),
            primary_tree_id=_rune(player.runes.primary_tree),
            secondary_tree_id=_rune(player.runes.secondary_tree),
        ),
    )


def _active_player(active: _ActivePlayer, roster: _Roster) -> ActivePlayer | None:
    if active.level is None or active.gold is None:
        return None
    abilities = active.abilities
    return ActivePlayer(
        slot=roster.slot(active.riot_id, active.summoner_name, active.game_name),
        level=active.level,
        gold=active.gold,
        ability_levels=(abilities.q.level, abilities.w.level, abilities.e.level, abilities.r.level),
        rune_ids=tuple(rune.id for rune in active.full_runes.general),
        stat_rune_ids=tuple(rune.id for rune in active.full_runes.stats),
    )


def _detail(event: _Event) -> str | None:
    text = event.dragon_type or event.turret or event.inhibitor or event.result
    return text if _DETAIL.match(text) else None


def _event(event: _Event, roster: _Roster) -> GameEvent:
    assisters = (roster.slot(name) for name in event.assisters)
    stolen = event.stolen if isinstance(event.stolen, bool) else event.stolen.lower() == "true"
    return GameEvent(
        event_id=event.event_id,
        kind=event.kind,
        time_s=event.time,
        killer_slot=roster.slot(event.killer or event.acer or event.recipient),
        victim_slot=roster.slot(event.victim),
        assister_slots=tuple(slot for slot in assisters if slot is not None),
        team=_team(event.acing_team),
        detail=_detail(event),
        stolen=stolen,
        kill_streak=event.kill_streak,
    )


def to_snapshot(payload: object) -> LiveSnapshot:
    """Map an `allgamedata` payload to the domain snapshot (names replaced by slots)."""
    try:
        data = _AllGameData.model_validate(payload)
    except ValidationError as exc:
        # The message names fields only; values (which may include names) are not echoed.
        fields = sorted({".".join(map(str, error["loc"])) for error in exc.errors()})
        raise InvalidPayloadError(SOURCE, f"allgamedata, fields {fields}") from None
    roster = _Roster(data.players)
    return LiveSnapshot(
        game_time_s=data.game_data.game_time,
        game_mode=data.game_data.game_mode,
        map_number=data.game_data.map_number,
        me=_active_player(data.active_player, roster),
        players=tuple(_player(slot, player) for slot, player in enumerate(data.players, start=1)),
        events=tuple(_event(event, roster) for event in data.events.events),
    )
