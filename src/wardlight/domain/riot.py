"""Riot identifiers and routing (docs/SPEC.md §5.3, checked against Riot's docs on 2026-11-29)."""

from dataclasses import dataclass
from enum import StrEnum

from wardlight.domain.errors import WardlightError


class Platform(StrEnum):
    """Platform routing values (the server a player plays on)."""

    BR1 = "br1"
    EUN1 = "eun1"
    EUW1 = "euw1"
    JP1 = "jp1"
    KR = "kr"
    LA1 = "la1"
    LA2 = "la2"
    NA1 = "na1"
    OC1 = "oc1"
    TR1 = "tr1"
    RU = "ru"
    PH2 = "ph2"
    SG2 = "sg2"
    TH2 = "th2"
    TW2 = "tw2"
    VN2 = "vn2"


class Region(StrEnum):
    """Regional routing values."""

    AMERICAS = "americas"
    ASIA = "asia"
    EUROPE = "europe"
    SEA = "sea"


_MATCH_REGION: dict[Platform, Region] = {
    Platform.NA1: Region.AMERICAS,
    Platform.BR1: Region.AMERICAS,
    Platform.LA1: Region.AMERICAS,
    Platform.LA2: Region.AMERICAS,
    Platform.KR: Region.ASIA,
    Platform.JP1: Region.ASIA,
    Platform.EUN1: Region.EUROPE,
    Platform.EUW1: Region.EUROPE,
    Platform.TR1: Region.EUROPE,
    Platform.RU: Region.EUROPE,
    Platform.OC1: Region.SEA,
    Platform.PH2: Region.SEA,
    Platform.SG2: Region.SEA,
    Platform.TH2: Region.SEA,
    Platform.TW2: Region.SEA,
    Platform.VN2: Region.SEA,
}


def match_region(platform: Platform) -> Region:
    """Regional value for match-v5 calls."""
    return _MATCH_REGION[platform]


def account_region(platform: Platform) -> Region:
    """Regional value for account-v1 calls (no SEA cluster: SEA platforms use ASIA)."""
    region = _MATCH_REGION[platform]
    return Region.ASIA if region is Region.SEA else region


class InvalidRiotIdError(WardlightError):
    """A Riot ID that does not follow Riot's format."""


GAME_NAME_LENGTH = range(3, 17)
TAG_LINE_LENGTH = range(3, 6)


@dataclass(frozen=True, slots=True)
class RiotId:
    """A player's Riot ID: game name (3-16 characters) and tag line (3-5 letters or digits)."""

    game_name: str
    tag_line: str

    def __post_init__(self) -> None:
        if len(self.game_name) not in GAME_NAME_LENGTH or self.game_name != self.game_name.strip():
            raise InvalidRiotIdError("game name must be 3 to 16 characters")
        if len(self.tag_line) not in TAG_LINE_LENGTH or not self.tag_line.isalnum():
            raise InvalidRiotIdError("tag line must be 3 to 5 letters or digits")

    @classmethod
    def parse(cls, text: str) -> RiotId:
        """Parse `Name#TAG`."""
        name, separator, tag = text.strip().rpartition("#")
        if not separator:
            raise InvalidRiotIdError("expected a Riot ID like Name#TAG")
        return cls(game_name=name.strip(), tag_line=tag.strip())

    def __str__(self) -> str:
        return f"{self.game_name}#{self.tag_line}"
