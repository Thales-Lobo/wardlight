import contextlib
import copy
import dataclasses
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.conftest import REPO_ROOT
from tests.unit.adapters.read_only import assert_no_write_path
from wardlight.adapters.outbound.live_client import client as live_client
from wardlight.adapters.outbound.live_client.client import ALL_GAME_DATA, ALLOWED_PATHS, LiveClient
from wardlight.adapters.outbound.live_client.models import to_snapshot
from wardlight.domain import live_game as domain
from wardlight.domain.champ_select import Position
from wardlight.domain.errors import InvalidPayloadError, SourceUnavailableError
from wardlight.domain.live_game import GameEvent, ItemSlot, Runes, Scores, Team

FIXTURES = REPO_ROOT / "tests" / "fixtures" / "live_client"
GAME: dict[str, Any] = json.loads((FIXTURES / "allgamedata.json").read_text("utf-8"))
CA = REPO_ROOT / "certs" / "riotgames.pem"


def game(**changes: Any) -> dict[str, Any]:
    """A deep copy of the fixture with top-level sections replaced."""
    return {**copy.deepcopy(GAME), **changes}


class Recorder:
    def __init__(self, handler: Callable[[httpx2.Request], httpx2.Response]) -> None:
        self.handler = handler
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.handler(request)


def make(
    handler: Callable[[httpx2.Request], httpx2.Response] = lambda _: httpx2.Response(
        200, json=GAME
    ),
) -> tuple[LiveClient, Recorder]:
    recorder = Recorder(handler)
    client = LiveClient(
        "https://127.0.0.1:2999", ca_path=CA, transport=httpx2.MockTransport(recorder)
    )
    return client, recorder


# --- client


def _raise(error: type[httpx2.HTTPError]) -> Callable[[httpx2.Request], httpx2.Response]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise error("failed", request=request)  # type: ignore[call-arg]

    return handler


async def test_the_game_is_read_with_one_get_of_allgamedata() -> None:
    client, recorder = make()
    snapshot = await client.snapshot()
    assert snapshot is not None
    assert snapshot.game_time_s == pytest.approx(905.42)
    (request,) = recorder.requests
    assert (request.method, request.url.path) == ("GET", ALL_GAME_DATA)
    assert str(request.url).startswith("https://127.0.0.1:2999/")
    assert "authorization" not in request.headers
    await client.aclose()


@pytest.mark.parametrize(
    "handler",
    [
        lambda _: httpx2.Response(404, json={"errorCode": "RESOURCE_NOT_FOUND", "httpStatus": 404}),
        _raise(httpx2.ConnectError),
        _raise(httpx2.ConnectTimeout),
    ],
    ids=["loading", "no game", "no game behind WSL mirrored networking"],
)
async def test_no_game_or_a_loading_game_reads_as_none(
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> None:
    client, _ = make(handler)
    assert await client.snapshot() is None
    await client.aclose()


@pytest.mark.parametrize(
    ("handler", "reason"),
    [
        (_raise(httpx2.ReadTimeout), "no answer in time"),
        (_raise(httpx2.RemoteProtocolError), "RemoteProtocolError"),
        (lambda _: httpx2.Response(503), "HTTP 503"),
    ],
)
async def test_failures_become_source_unavailable(
    handler: Callable[[httpx2.Request], httpx2.Response], reason: str
) -> None:
    client, _ = make(handler)
    with pytest.raises(SourceUnavailableError, match=reason):
        await client.snapshot()
    await client.aclose()


async def test_invalid_json_is_an_invalid_payload() -> None:
    client, _ = make(lambda _: httpx2.Response(200, content=b"{not json"))
    with pytest.raises(InvalidPayloadError, match="invalid JSON"):
        await client.snapshot()
    await client.aclose()


# --- mapping


def test_players_are_slots_in_the_order_the_game_lists_them() -> None:
    snapshot = to_snapshot(GAME)
    assert [p.slot for p in snapshot.players] == list(range(1, 11))
    assert [p.team for p in snapshot.players] == [Team.ORDER] * 5 + [Team.CHAOS] * 5
    jungler = snapshot.player(7)
    assert jungler == domain.Player(
        slot=7,
        team=Team.CHAOS,
        champion_key="MonkeyKing",
        position=Position.JUNGLE,
        level=10,
        is_bot=False,
        is_dead=True,
        respawn_s=12.5,
        items=(ItemSlot(1001, 0, 1), ItemSlot(2003, 1, 2), ItemSlot(3340, 6, 1)),
        scores=Scores(kills=2, deaths=1, assists=3, creep_score=129, ward_score=11.0),
        spell_keys=("SummonerFlash", "SummonerSmite"),
        runes=Runes(keystone_id=8112, primary_tree_id=8100, secondary_tree_id=8200),
    )
    assert snapshot.player(11) is None
    assert (snapshot.game_mode, snapshot.map_number, snapshot.game_ended) == ("CLASSIC", 11, False)


def test_the_active_player_is_found_by_riot_id() -> None:
    me = to_snapshot(GAME).me
    assert me == domain.ActivePlayer(
        slot=3,
        level=11,
        gold=1234.5,
        ability_levels=(5, 2, 2, 2),
        rune_ids=(8112, 8126, 8138, 8105, 8226, 8210),
        stat_rune_ids=(5008, 5008, 5001),
    )


def test_event_names_become_slots_and_the_rest_is_dropped() -> None:
    events = {event.event_id: event for event in to_snapshot(GAME).events}
    assert events[2] == GameEvent(2, "FirstBlood", 190.2, killer_slot=3)
    assert events[3] == GameEvent(3, "ChampionKill", 190.2, 3, 8, (2,))  # bare and full names
    assert events[5].detail == "Fire"
    assert events[5].assister_slots == (3, 5)
    assert events[6].killer_slot is None  # a turret
    assert events[7].killer_slot is None  # two players share that game name: not guessed
    assert events[7].assister_slots == (10,)
    assert events[9].detail == "Turret_T2_L_03_A"
    assert events[10].killer_slot is None  # a minion
    assert events[11].stolen is True
    assert events[13].kill_streak == 2
    assert (events[14].killer_slot, events[14].team) == (3, Team.ORDER)
    assert events[17] == GameEvent(17, "FeatUpdate", 870.0)  # unknown kind: kept, no free text
    assert 15 not in events  # invalid kind
    assert 16 not in events  # invalid time


def test_spectating_means_no_active_player() -> None:
    spectating = game(activePlayer={"error": "Spectator mode doesn't currently support this"})
    assert to_snapshot(spectating).me is None


def test_a_game_that_just_started_or_ended_still_maps() -> None:
    bare = to_snapshot({"gameData": {"gameTime": 0.0}})
    assert (bare.players, bare.events, bare.me) == ((), (), None)
    ended = game(
        events={
            "Events": [{"EventID": 0, "EventName": "GameEnd", "EventTime": 1500.0, "Result": "Win"}]
        }
    )
    snapshot = to_snapshot(ended)
    assert snapshot.game_ended
    assert snapshot.events[0].detail == "Win"


def test_unknown_values_degrade_instead_of_failing() -> None:
    odd = game()
    player = odd["allPlayers"][0]
    player.update(team="NEUTRAL", position="NONE", rawChampionName="Strange Champion")
    player["summonerSpells"]["summonerSpellOne"]["rawDisplayName"] = "SomethingElse"
    player["runes"] = {}
    mapped = to_snapshot(odd).players[0]
    assert (mapped.team, mapped.position, mapped.champion_key) == (None, None, None)
    assert mapped.spell_keys == (None, "SummonerTeleport")
    assert mapped.runes == Runes(None, None, None)


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"gameData": {"gameTime": -1}},
        {"gameData": {"gameTime": 1, "gameMode": "canary mode with spaces"}},
        game(allPlayers=[GAME["allPlayers"][0]] * 21),
        "a string",
    ],
)
def test_invalid_payloads_are_refused(bad: object) -> None:
    with pytest.raises(InvalidPayloadError):
        to_snapshot(bad)


def test_invalid_payloads_name_fields_but_never_values() -> None:
    bad = game()
    bad["allPlayers"][0]["riotId"] = "canary" * 20  # too long
    with pytest.raises(InvalidPayloadError, match=r"allPlayers\.0\.riotId") as error:
        to_snapshot(bad)
    assert "canary" not in str(error.value).lower()


# --- guardrails (docs/RIOT_POLICY.md rules 1 and 7)


def _dumped(snapshot: domain.LiveSnapshot) -> str:
    return json.dumps(dataclasses.asdict(snapshot), default=str) + repr(snapshot)


def test_no_player_name_reaches_the_snapshot() -> None:
    dumped = _dumped(to_snapshot(GAME)).lower()
    assert "canary" not in dumped
    assert "#cn" not in dumped


@given(
    st.lists(
        st.text(min_size=1, max_size=16).map(lambda text: f"zq{text}"), min_size=10, max_size=10
    )
)
def test_no_generated_name_reaches_the_snapshot(names: list[str]) -> None:
    payload = game()
    for player, name in zip(payload["allPlayers"], names, strict=True):
        player.update(riotId=f"{name}#zq1", riotIdGameName=name, summonerName=f"{name}#zq1")
    payload["events"] = {
        "Events": [
            {
                "EventID": i,
                "EventName": "ChampionKill",
                "EventTime": 1.0,
                "KillerName": name,
                "VictimName": names[-1 - i],
                "Assisters": names[:3],
            }
            for i, name in enumerate(names)
        ]
    }
    payload["activePlayer"]["riotId"] = f"{names[2]}#zq1"
    snapshot = to_snapshot(payload)
    assert "zq" not in _dumped(snapshot)
    assert snapshot.me is not None
    assert snapshot.me.slot in {index + 1 for index, name in enumerate(names) if name == names[2]}


@given(
    st.recursive(
        st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=8),
        lambda children: (
            st.lists(children, max_size=4)
            | st.dictionaries(st.text(max_size=12), children, max_size=4)
        ),
    )
)
def test_any_payload_maps_or_is_refused_cleanly(payload: object) -> None:
    with contextlib.suppress(InvalidPayloadError):
        to_snapshot(payload)


def test_domain_types_have_no_name_fields() -> None:
    types = (domain.LiveSnapshot, domain.Player, domain.ActivePlayer, domain.GameEvent)
    names = {field.name for cls in types for field in dataclasses.fields(cls)}
    assert not {n for n in names if "name" in n or "riot" in n or "summoner" in n}


async def test_only_allow_listed_gets_are_ever_sent() -> None:
    client, recorder = make()
    await client.snapshot()
    assert {(r.method, r.url.path) for r in recorder.requests} <= {
        ("GET", path) for path in ALLOWED_PATHS
    }
    with pytest.raises(ValueError, match="not allowed"):
        await client._get("/liveclientdata/activeplayername")
    await client.aclose()


def test_adapter_code_has_no_write_path() -> None:
    assert_no_write_path(Path(live_client.__file__).parent)


# --- recording


class Sink:
    def __init__(self, active: bool = True) -> None:
        self.active = active
        self.samples: list[tuple[str, object | None, str | None]] = []

    def record(
        self, source: object, endpoint: str, data: object | None, error: str | None = None
    ) -> None:
        self.samples.append((endpoint, data, error))


def recording(handler: Callable[[httpx2.Request], httpx2.Response], sink: Sink) -> LiveClient:
    return LiveClient(
        "https://127.0.0.1:2999", ca_path=CA, transport=httpx2.MockTransport(handler), sink=sink
    )


async def test_while_recording_raw_payloads_and_the_spec_once_per_game_are_sent() -> None:
    answers = iter([GAME, GAME, None, GAME])

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/swagger/v3/openapi.json":
            return httpx2.Response(200, json={"openapi": "3.0.0"})
        payload = next(answers)
        return httpx2.Response(404) if payload is None else httpx2.Response(200, json=payload)

    sink = Sink()
    client = recording(handler, sink)
    for _ in range(4):
        await client.snapshot()
    assert [(endpoint, error) for endpoint, _, error in sink.samples] == [
        ("allgamedata", None),
        ("openapi", None),
        ("allgamedata", None),
        ("allgamedata", "no game"),
        ("allgamedata", None),
        ("openapi", None),  # a new game: captured again
    ]
    assert sink.samples[0][1] == GAME
    await client.aclose()


async def test_failures_are_recorded_and_a_missing_spec_does_not_stop_the_game() -> None:
    game_answers = iter([httpx2.Response(503), httpx2.Response(200, json=GAME)])

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/swagger/v3/openapi.json":
            raise httpx2.ReadTimeout("slow", request=request)
        return next(game_answers)

    sink = Sink()
    client = recording(handler, sink)
    with pytest.raises(SourceUnavailableError):
        await client.snapshot()
    assert await client.snapshot() is not None
    assert [(endpoint, error) for endpoint, _, error in sink.samples] == [
        ("allgamedata", "SourceUnavailableError"),
        ("allgamedata", None),
        ("openapi", "SourceUnavailableError"),
    ]
    await client.aclose()


async def test_nothing_is_sent_while_recording_is_off() -> None:
    sink = Sink(active=False)
    client = recording(lambda _: httpx2.Response(200, json=GAME), sink)
    await client.snapshot()
    assert sink.samples == []
    await client.aclose()
