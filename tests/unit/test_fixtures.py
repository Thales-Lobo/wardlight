"""Fixtures hold no real player data (CLAUDE.md rule 2, ADR 0007)."""

import re
from pathlib import Path

import pytest

from tests.conftest import REPO_ROOT
from wardlight.adapters.outbound.recording.anonymize import PLACEHOLDER
from wardlight.adapters.outbound.recording.files import read_recording
from wardlight.domain.recording import LIVE_ALL_GAME_DATA

RECORDINGS = sorted((REPO_ROOT / "tests" / "fixtures" / "recordings").glob("*.jsonl.gz"))
GAME_OBJECT = re.compile(r"^(Turret|Minion|Barracks|SRU|Sru)_?[A-Za-z0-9_]*$")
NAME_FIELDS = ("riotId", "riotIdGameName", "summonerName")
EVENT_NAME_FIELDS = ("KillerName", "VictimName", "Acer", "Recipient")


def _names(data: object) -> list[str]:
    """Every player name and event actor in an `allgamedata` payload."""
    if not isinstance(data, dict):
        return []
    people = [*data.get("allPlayers", []), data.get("activePlayer", {})]
    names = [p.get(f) for p in people if isinstance(p, dict) for f in NAME_FIELDS]
    events = data.get("events", {}).get("Events", [])
    for event in events:
        names += [event.get(field) for field in EVENT_NAME_FIELDS]
        names += event.get("Assisters", [])
    return [name for name in names if isinstance(name, str)]


def test_there_is_a_recording_fixture() -> None:
    assert RECORDINGS, "tests/fixtures/recordings/ should hold at least the synthetic game"


@pytest.mark.parametrize("path", RECORDINGS, ids=lambda path: path.name)
def test_recording_fixtures_are_anonymized(path: Path) -> None:
    header, samples = read_recording(path)
    assert header.anonymized, f"{path.name}: run `uv run wardlight anonymize` on it"
    for sample in samples:
        if sample.endpoint != LIVE_ALL_GAME_DATA:
            continue
        for name in _names(sample.data):
            assert PLACEHOLDER.match(name) or GAME_OBJECT.match(name), f"{path.name}: {name!r}"
