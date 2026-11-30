from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from wardlight.domain.accounts import Account
from wardlight.domain.riot import (
    InvalidRiotIdError,
    Platform,
    Region,
    RiotId,
    account_region,
    match_region,
)


@pytest.mark.parametrize(
    ("platform", "region"),
    [
        (Platform.NA1, Region.AMERICAS),
        (Platform.BR1, Region.AMERICAS),
        (Platform.LA2, Region.AMERICAS),
        (Platform.KR, Region.ASIA),
        (Platform.JP1, Region.ASIA),
        (Platform.EUW1, Region.EUROPE),
        (Platform.TR1, Region.EUROPE),
        (Platform.RU, Region.EUROPE),
        (Platform.OC1, Region.SEA),
        (Platform.SG2, Region.SEA),
        (Platform.VN2, Region.SEA),
    ],
)
def test_match_routing(platform: Platform, region: Region) -> None:
    assert match_region(platform) is region


@given(st.sampled_from(Platform))
def test_every_platform_routes_and_account_routing_never_uses_sea(platform: Platform) -> None:
    assert match_region(platform) in Region
    assert account_region(platform) is not Region.SEA


def test_sea_platforms_use_asia_for_accounts() -> None:
    assert account_region(Platform.OC1) is Region.ASIA
    assert account_region(Platform.EUW1) is Region.EUROPE


def test_parse_riot_id() -> None:
    riot_id = RiotId.parse("  Some Player #EUW ")
    assert riot_id == RiotId("Some Player", "EUW")
    assert str(riot_id) == "Some Player#EUW"
    assert RiotId.parse("A#B#TAG1").game_name == "A#B"


@pytest.mark.parametrize(
    "text", ["NoTag", "ab#EUW", "x" * 17 + "#EUW", "Player#E", "Player#TOOLONG", "Player#E-W"]
)
def test_invalid_riot_ids(text: str) -> None:
    with pytest.raises(InvalidRiotIdError):
        RiotId.parse(text)


def test_account_with_puuid_is_a_copy() -> None:
    account = Account(RiotId("Player", "EUW"), Platform.EUW1, datetime(2026, 1, 1, tzinfo=UTC))
    updated = account.with_puuid("p")
    assert updated.puuid == "p"
    assert account.puuid is None
