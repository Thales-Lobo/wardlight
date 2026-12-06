"""Riot API responses, validated before they leave the adapter (docs/SPEC.md §5.3).

Matches and timelines are kept raw (ADR 0007: the match importer stores them and the metrics read
them); only their identity is checked here: the match id must be the one asked for. Errors name the
response and its fields, never the values (which include players' names).
"""

from collections.abc import Mapping
from typing import Annotated, cast

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from wardlight.application.ports.storage import JsonValue
from wardlight.domain.errors import InvalidPayloadError
from wardlight.domain.riot import InvalidRiotIdError, RiotAccount, RiotId

SOURCE = "Riot API"
MATCH_ID_PATTERN = r"^[A-Z0-9]{2,5}_[0-9]{1,20}$"
_PUUID_PATTERN = r"^[A-Za-z0-9_-]{40,100}$"
_MAX_IDS = 100


class _Read(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, hide_input_in_errors=True)


class _Account(_Read):
    puuid: str = Field(pattern=_PUUID_PATTERN)
    game_name: str = Field(alias="gameName", max_length=64)
    tag_line: str = Field(alias="tagLine", max_length=16)


class _Metadata(_Read):
    match_id: str = Field(alias="matchId", pattern=MATCH_ID_PATTERN)


class _Match(_Read):
    metadata: _Metadata
    info: dict[str, object]


class _Status(_Read):
    id: str = Field(max_length=16)


_MATCH_IDS = TypeAdapter(
    Annotated[list[Annotated[str, Field(pattern=MATCH_ID_PATTERN)]], Field(max_length=_MAX_IDS)]
)


def _invalid(what: str, error: ValidationError) -> InvalidPayloadError:
    fields = sorted({".".join(map(str, item["loc"])) or "(root)" for item in error.errors()})
    return InvalidPayloadError(SOURCE, f"{what}, fields {fields}")


def to_account(payload: object) -> RiotAccount:
    """An account-v1 account."""
    try:
        account = _Account.model_validate(payload)
        return RiotAccount(account.puuid, RiotId(account.game_name, account.tag_line))
    except ValidationError as exc:
        raise _invalid("account", exc) from None
    except InvalidRiotIdError:
        raise InvalidPayloadError(SOURCE, "account, fields ['gameName', 'tagLine']") from None


def to_match_ids(payload: object) -> list[str]:
    """Match ids, newest first, as match-v5 lists them."""
    try:
        return _MATCH_IDS.validate_python(payload)
    except ValidationError as exc:
        raise _invalid("match ids", exc) from None


def to_match(payload: object, match_id: str, what: str) -> Mapping[str, JsonValue]:
    """A raw match or timeline, once its `metadata.matchId` is checked against `match_id`."""
    try:
        match = _Match.model_validate(payload)
    except ValidationError as exc:
        raise _invalid(what, exc) from None
    if match.metadata.match_id != match_id:
        raise InvalidPayloadError(SOURCE, f"{what} of another match")
    return cast("Mapping[str, JsonValue]", payload)  # a JSON object: validated above


def check_status(payload: object) -> None:
    """A lol-status-v4 platform answer (only its shape matters: the key worked)."""
    try:
        _Status.model_validate(payload)
    except ValidationError as exc:
        raise _invalid("platform status", exc) from None
