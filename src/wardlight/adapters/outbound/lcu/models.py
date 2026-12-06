"""The champion select session, read through an allow-list of fields (docs/RIOT_POLICY.md rule 7).

Each model declares the only fields it reads; everything else in the payload, including every
identity field (names, PUUIDs, summoner IDs, aliases), is ignored and never stored. Enemies are
read through a smaller model than allies, so that what the client hides about them cannot leak.
"""

import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from wardlight.domain.champ_select import Ally, ChampSelect, Enemy, Position, SelectStage
from wardlight.domain.errors import InvalidPayloadError

_PHASE = re.compile(r"^[A-Za-z]{1,32}$")
_MAX_PLAYERS = 16
_MAX_BANS = 32
_Id = Annotated[int, Field(ge=-1, le=1_000_000)]


class _Read(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class _AllyMember(_Read):
    cell_id: _Id = Field(alias="cellId")
    champion_id: _Id = Field(default=0, alias="championId")
    champion_pick_intent: _Id = Field(default=0, alias="championPickIntent")
    assigned_position: str = Field(default="", alias="assignedPosition", max_length=16)
    spell1_id: _Id = Field(default=0, alias="spell1Id")
    spell2_id: _Id = Field(default=0, alias="spell2Id")


class _EnemyMember(_Read):
    cell_id: _Id = Field(alias="cellId")
    champion_id: _Id = Field(default=0, alias="championId")


class _Bans(_Read):
    my_team_bans: list[_Id] = Field(default_factory=list, alias="myTeamBans", max_length=_MAX_BANS)
    their_team_bans: list[_Id] = Field(
        default_factory=list, alias="theirTeamBans", max_length=_MAX_BANS
    )


class _Timer(_Read):
    phase: str = Field(default="", max_length=32)


class _Session(_Read):
    game_id: int = Field(default=0, alias="gameId", ge=0)
    local_player_cell_id: _Id = Field(alias="localPlayerCellId")
    my_team: list[_AllyMember] = Field(
        default_factory=list, alias="myTeam", max_length=_MAX_PLAYERS
    )
    their_team: list[_EnemyMember] = Field(
        default_factory=list, alias="theirTeam", max_length=_MAX_PLAYERS
    )
    bans: _Bans = Field(default_factory=_Bans)
    timer: _Timer = Field(default_factory=_Timer)


def _champion(champion_id: int) -> int | None:
    return champion_id if champion_id > 0 else None


def _ally(member: _AllyMember) -> Ally:
    position = member.assigned_position.lower()
    spells = (member.spell1_id, member.spell2_id)
    return Ally(
        cell_id=member.cell_id,
        champion_id=_champion(member.champion_id),
        intent_champion_id=_champion(member.champion_pick_intent),
        position=Position(position) if position in Position else None,
        spell_ids=spells if min(spells) > 0 else None,
    )


def to_phase(payload: object) -> str:
    """The gameflow phase name (`Lobby`, `ChampSelect`, `InProgress`…)."""
    if not isinstance(payload, str) or not _PHASE.match(payload):
        raise InvalidPayloadError("LCU", "the gameflow phase is not a phase name")
    return payload


def _session(payload: object) -> _Session:
    try:
        return _Session.model_validate(payload)
    except ValidationError as exc:
        # The message names fields only; values (which may include names) are not echoed.
        fields = sorted({".".join(map(str, error["loc"])) for error in exc.errors()})
        raise InvalidPayloadError("LCU", f"champion select session, fields {fields}") from None


def allow_listed_session(payload: object) -> dict[str, object]:
    """The session in its raw shape with only the allow-listed fields: what a recording keeps."""
    return _session(payload).model_dump(by_alias=True)


def to_champ_select(payload: object) -> ChampSelect:
    """Map an LCU champion select session to the domain object (identities dropped)."""
    session = _session(payload)
    stage = session.timer.phase.upper()
    bans = [*session.bans.my_team_bans, *session.bans.their_team_bans]
    return ChampSelect(
        game_id=session.game_id or None,
        stage=SelectStage(stage) if stage in SelectStage else SelectStage.UNKNOWN,
        local_cell_id=session.local_player_cell_id,
        allies=tuple(_ally(member) for member in session.my_team),
        enemies=tuple(
            Enemy(cell_id=member.cell_id, champion_id=_champion(member.champion_id))
            for member in session.their_team
        ),
        bans=tuple(champion for champion in bans if champion > 0),
    )
