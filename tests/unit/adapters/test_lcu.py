import base64
import dataclasses
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tests.conftest import REPO_ROOT
from tests.unit.adapters.read_only import assert_no_write_path
from wardlight.adapters.outbound.lcu import client as lcu_client
from wardlight.adapters.outbound.lcu.client import (
    ALLOWED_PATHS,
    CHAMP_SELECT_SESSION,
    GAMEFLOW_PHASE,
    LcuClient,
)
from wardlight.adapters.outbound.lcu.lockfile import parse_lockfile, read_lockfile
from wardlight.adapters.outbound.lcu.models import to_champ_select
from wardlight.domain import champ_select as domain
from wardlight.domain.champ_select import Ally, Enemy, Position, SelectStage
from wardlight.domain.errors import InvalidPayloadError, SourceUnavailableError

FIXTURES = REPO_ROOT / "tests" / "fixtures" / "lcu"
SESSION: dict[str, Any] = json.loads((FIXTURES / "champ_select_session.json").read_text("utf-8"))
CA = REPO_ROOT / "certs" / "riotgames.pem"
PASSWORD = "canary-lcu-password-0001"
LOCKFILE = f"LeagueClient:12345:54321:{PASSWORD}:https"
IDENTITY_FIELDS = {
    "gameName",
    "tagLine",
    "puuid",
    "summonerId",
    "obfuscatedPuuid",
    "obfuscatedSummonerId",
    "internalName",
    "playerAlias",
    "nameVisibilityType",
}


def lcu_api(request: httpx2.Request) -> httpx2.Response:
    if request.url.path == GAMEFLOW_PHASE:
        return httpx2.Response(200, json="ChampSelect")
    if request.url.path == CHAMP_SELECT_SESSION:
        return httpx2.Response(200, json=SESSION)
    return httpx2.Response(404)


class Recorder:
    def __init__(self, handler: Callable[[httpx2.Request], httpx2.Response]) -> None:
        self.handler = handler
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.handler(request)


def make(
    tmp_path: Path,
    handler: Callable[[httpx2.Request], httpx2.Response] = lcu_api,
    lockfile: str | None = LOCKFILE,
    sink: Sink | None = None,
) -> tuple[LcuClient, Recorder, list[str], Path]:
    path = tmp_path / "lockfile"
    if lockfile is not None:
        path.write_text(lockfile, encoding="utf-8")
    recorder = Recorder(handler)
    seen: list[str] = []
    client = LcuClient(
        path,
        ca_path=CA,
        on_secret_seen=seen.append,
        transport=httpx2.MockTransport(recorder),
        sink=sink,
    )
    return client, recorder, seen, path


# --- lockfile


def test_lockfile_is_parsed_and_its_password_kept_out_of_repr() -> None:
    lockfile = parse_lockfile(LOCKFILE + "\n")
    assert lockfile.port == 54321
    assert lockfile.password == PASSWORD
    assert PASSWORD not in repr(lockfile)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "LeagueClient:1:54321:short:https",
        "LeagueClient:1:70000:canary-lcu-password-0001:https",
        "LeagueClient:1:54321:canary-lcu-password-0001:http",
        "LeagueClient:1:54321:bad password with spaces:https",
        "LeagueClient:1:54321:canary-lcu-password-0001:https:extra",
    ],
)
def test_malformed_lockfiles_never_echo_their_contents(text: str) -> None:
    with pytest.raises(InvalidPayloadError) as error:
        parse_lockfile(text)
    assert "canary" not in str(error.value)


def test_missing_lockfile_means_no_client_and_oversized_is_refused(tmp_path: Path) -> None:
    assert read_lockfile(tmp_path / "missing") is None
    big = tmp_path / "big"
    big.write_text("x" * 2000, encoding="utf-8")
    with pytest.raises(InvalidPayloadError):
        read_lockfile(big)
    with pytest.raises(SourceUnavailableError):
        read_lockfile(tmp_path)  # a directory cannot be read


# --- client


async def test_phase_and_session_are_read_with_basic_auth(tmp_path: Path) -> None:
    client, recorder, seen, _ = make(tmp_path)
    assert await client.gameflow_phase() == "ChampSelect"
    session = await client.champ_select()
    assert session is not None
    assert session.me == Ally(
        cell_id=2,
        champion_id=103,
        intent_champion_id=None,
        position=Position.MIDDLE,
        spell_ids=(4, 14),
    )
    request = recorder.requests[0]
    assert request.url.host == "127.0.0.1"
    assert request.url.port == 54321
    credentials = base64.b64encode(f"riot:{PASSWORD}".encode()).decode()
    assert request.headers["Authorization"] == f"Basic {credentials}"
    assert seen == [PASSWORD, PASSWORD]  # registered with the redactor on every read
    await client.aclose()


async def test_no_lockfile_means_the_client_is_not_running(tmp_path: Path) -> None:
    client, recorder, seen, _ = make(tmp_path, lockfile=None)
    assert await client.gameflow_phase() is None
    assert await client.champ_select() is None
    assert recorder.requests == []
    assert seen == []


async def test_a_restarted_client_is_picked_up_from_the_new_lockfile(tmp_path: Path) -> None:
    client, recorder, _, path = make(tmp_path)
    await client.gameflow_phase()
    path.write_text("LeagueClient:99:60000:canary-lcu-password-0002:https", encoding="utf-8")
    await client.gameflow_phase()
    assert [r.url.port for r in recorder.requests] == [54321, 60000]
    path.unlink()
    assert await client.gameflow_phase() is None
    await client.aclose()


async def test_outside_champion_select_the_session_is_none(tmp_path: Path) -> None:
    client, _, _, _ = make(tmp_path, lambda request: httpx2.Response(404))
    assert await client.champ_select() is None
    await client.aclose()


def _raise(error: type[httpx2.HTTPError]) -> Callable[[httpx2.Request], httpx2.Response]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise error("canary failure", request=request)  # type: ignore[call-arg]

    return handler


async def test_refused_connection_means_a_stale_lockfile(tmp_path: Path) -> None:
    client, _, _, _ = make(tmp_path, _raise(httpx2.ConnectError))
    assert await client.gameflow_phase() is None
    await client.aclose()


@pytest.mark.parametrize(
    ("handler", "match"),
    [
        (_raise(httpx2.ReadTimeout), "no answer in time"),
        (_raise(httpx2.RemoteProtocolError), "RemoteProtocolError"),
        (lambda request: httpx2.Response(401), "HTTP 401"),
        (lambda request: httpx2.Response(500), "HTTP 500"),
    ],
)
async def test_failures_become_source_unavailable(
    tmp_path: Path, handler: Callable[[httpx2.Request], httpx2.Response], match: str
) -> None:
    client, _, _, _ = make(tmp_path, handler)
    with pytest.raises(SourceUnavailableError, match=match):
        await client.gameflow_phase()
    await client.aclose()


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(200, content=b"not json"),
        httpx2.Response(200, json={"phase": "ChampSelect"}),
        httpx2.Response(200, json="Champ Select; rm -rf"),
    ],
)
async def test_invalid_phases_are_refused(tmp_path: Path, response: httpx2.Response) -> None:
    client, _, _, _ = make(tmp_path, lambda request: response)
    with pytest.raises(InvalidPayloadError):
        await client.gameflow_phase()
    await client.aclose()


# --- mapping


def test_session_maps_allies_enemies_bans_and_stage() -> None:
    session = to_champ_select(SESSION)
    assert session.game_id == 7000000001
    assert session.stage is SelectStage.BAN_PICK
    assert session.allies[0].intent_champion_id == 86
    assert session.allies[0].champion_id is None
    assert session.allies[3].spell_ids is None
    assert session.enemies[2] == Enemy(cell_id=7, champion_id=134)
    assert session.bans == (157, 238, 555, 84)


def test_unknown_values_degrade_instead_of_failing() -> None:
    session = to_champ_select(
        {
            "localPlayerCellId": 0,
            "myTeam": [{"cellId": 0, "assignedPosition": "support?"}],
            "timer": {"phase": "SOMETHING_NEW"},
        }
    )
    assert session.stage is SelectStage.UNKNOWN
    assert session.allies[0].position is None
    assert session.game_id is None


def test_invalid_sessions_name_fields_but_never_values() -> None:
    bad = {**SESSION, "myTeam": [{"cellId": "canary-not-a-number", "gameName": "CanaryAlly0"}]}
    with pytest.raises(InvalidPayloadError, match=r"myTeam\.0\.cellId") as error:
        to_champ_select(bad)
    assert "canary" not in str(error.value).lower()
    with pytest.raises(InvalidPayloadError):
        to_champ_select({**SESSION, "theirTeam": [{"cellId": 1}] * 40})


# --- guardrails (docs/RIOT_POLICY.md rules 6 and 7)


def test_no_identity_reaches_the_domain_object() -> None:
    session = to_champ_select(SESSION)
    dumped = json.dumps(dataclasses.asdict(session)) + repr(session)
    assert "canary" not in dumped.lower()
    for value in (800000, 800002, 900002, 600007, 700007):  # summoner IDs in the fixture
        assert str(value) not in dumped


def test_domain_types_have_no_identity_fields() -> None:
    names = {
        field.name
        for cls in (domain.ChampSelect, domain.Ally, domain.Enemy)
        for field in dataclasses.fields(cls)
    }
    lowered = {name.replace("_", "").lower() for name in names}
    assert not lowered & {name.lower() for name in IDENTITY_FIELDS}
    assert {field.name for field in dataclasses.fields(domain.Enemy)} == {"cell_id", "champion_id"}


async def test_only_allow_listed_gets_are_ever_sent(tmp_path: Path) -> None:
    client, recorder, _, _ = make(tmp_path)
    await client.gameflow_phase()
    await client.champ_select()
    assert {(r.method, r.url.path) for r in recorder.requests} <= {
        ("GET", path) for path in ALLOWED_PATHS
    }
    with pytest.raises(ValueError, match="not allowed"):
        await client._get("/lol-champ-select/v1/session/actions/1")
    await client.aclose()


def test_adapter_code_has_no_write_path() -> None:
    assert_no_write_path(Path(lcu_client.__file__).parent)


async def test_the_lockfile_is_never_changed(tmp_path: Path) -> None:
    client, _, _, path = make(tmp_path)
    before = (path.read_bytes(), path.stat().st_mtime_ns)
    await client.gameflow_phase()
    await client.champ_select()
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    await client.aclose()


# --- recording (docs/RIOT_POLICY.md rule 7: identities never reach a recording)


class Sink:
    active = True

    def __init__(self) -> None:
        self.samples: list[tuple[str, object | None, str | None]] = []

    def record(
        self, source: object, endpoint: str, data: object | None, error: str | None = None
    ) -> None:
        self.samples.append((endpoint, data, error))


async def test_recorded_sessions_keep_only_the_allow_listed_fields(tmp_path: Path) -> None:
    sink = Sink()
    client, _, _, _ = make(tmp_path, sink=sink)
    assert await client.gameflow_phase() == "ChampSelect"
    session = await client.champ_select()
    phase, recorded = sink.samples
    assert phase == ("gameflow-phase", "ChampSelect", None)
    endpoint, data, error = recorded
    assert (endpoint, error) == ("champ-select-session", None)
    dumped = json.dumps(data).lower()
    assert "canary" not in dumped
    assert not any(field.lower() in dumped for field in IDENTITY_FIELDS)
    assert to_champ_select(data) == session  # a replay maps it to the same session
    await client.aclose()


async def test_failures_and_absences_are_recorded(tmp_path: Path) -> None:
    sink = Sink()
    failing, _, _, _ = make(tmp_path, handler=lambda _: httpx2.Response(500), sink=sink)
    with pytest.raises(SourceUnavailableError):
        await failing.gameflow_phase()
    (tmp_path / "lockfile").unlink()  # the client closed
    assert await failing.champ_select() is None
    assert sink.samples == [
        ("gameflow-phase", None, "SourceUnavailableError"),
        ("champ-select-session", None, "no answer"),
    ]
    await failing.aclose()
