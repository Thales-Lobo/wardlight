import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import REPO_ROOT
from wardlight.adapters.outbound.live_client.models import to_snapshot
from wardlight.adapters.outbound.recording import files
from wardlight.adapters.outbound.recording.anonymize import PLACEHOLDER, anonymize_recording
from wardlight.adapters.outbound.recording.files import GzipRecordingFile, read_recording
from wardlight.adapters.outbound.recording.folder import RecordingFolder
from wardlight.adapters.outbound.recording.replay import ReplayClock, ReplaySources
from wardlight.domain.champ_select import SelectStage
from wardlight.domain.recording import (
    LCU_PHASE,
    LCU_SESSION,
    LIVE_ALL_GAME_DATA,
    RecordingFormatError,
    RecordingHeader,
    ReplaySpeed,
    Sample,
    SampleSource,
)

FIXTURES = REPO_ROOT / "tests" / "fixtures"
GAME: dict[str, Any] = json.loads((FIXTURES / "live_client" / "allgamedata.json").read_text())
SYNTHETIC = FIXTURES / "recordings" / "synthetic_game.jsonl.gz"
HEADER = RecordingHeader(datetime(2026, 12, 6, tzinfo=UTC), "1.0.0", 1.0)
LCU, LIVE = SampleSource.LCU, SampleSource.LIVE_CLIENT


def write(path: Path, samples: list[Sample], header: RecordingHeader = HEADER) -> int:
    file = GzipRecordingFile(path, header)
    for sample in samples:
        file.write(sample)
    return file.close(samples[-1].t if samples else 0.0)


def lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in gzip.decompress(path.read_bytes()).splitlines()]


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


# --- files


def test_a_recording_round_trips(tmp_path: Path) -> None:
    samples = [
        Sample(0.0, LCU, LCU_PHASE, "ChampSelect"),
        Sample(1.5, LIVE, LIVE_ALL_GAME_DATA, None, "no game"),
        Sample(2.25, LIVE, LIVE_ALL_GAME_DATA, {"gameData": {"gameTime": 1.0}}),
    ]
    path = tmp_path / "game.jsonl.gz"
    assert write(path, samples) == path.stat().st_size
    header, read = read_recording(path)
    assert header == HEADER
    assert list(read) == samples
    written = lines(path)
    assert written[0]["format"] == "wardlight.recording"
    assert [line.get("status") for line in written[1:4]] == [200, None, 200]
    assert written[-1] == {"type": "footer", "t": 2.25, "samples": 3}


def test_the_same_samples_give_the_same_bytes(tmp_path: Path) -> None:
    samples = [Sample(0.0, LCU, LCU_PHASE, "Lobby")]
    write(tmp_path / "a.jsonl.gz", samples)
    write(tmp_path / "b.jsonl.gz", samples)
    assert (tmp_path / "a.jsonl.gz").read_bytes() == (tmp_path / "b.jsonl.gz").read_bytes()


def _gzip(path: Path, *lines_: object) -> Path:
    path.write_bytes(gzip.compress("".join(json.dumps(line) + "\n" for line in lines_).encode()))
    return path


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ([{"type": "header", "format": "other"}], "not a Wardlight recording"),
        ([{**files.header_line(HEADER), "version": 2}], "version 2 is not supported"),
        ([{**files.header_line(HEADER), "created_at": "yesterday"}], "incomplete"),
        ([], "empty"),
        (["a string"], "not a JSON object"),
    ],
)
def test_unreadable_recordings_say_why(tmp_path: Path, content: list[object], reason: str) -> None:
    with pytest.raises(RecordingFormatError, match=reason):
        read_recording(_gzip(tmp_path / "bad.jsonl.gz", *content))


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ({"type": "other"}, "unexpected line type"),
        ({"type": "sample", "t": -1, "source": "lcu", "endpoint": "x"}, "time or source"),
        ({"type": "sample", "t": 1, "source": "disk", "endpoint": "x"}, "time or source"),
        ({"type": "sample", "t": 1, "source": "lcu", "endpoint": ""}, "endpoint"),
    ],
)
def test_bad_lines_are_refused(tmp_path: Path, line: object, reason: str) -> None:
    path = _gzip(tmp_path / "bad.jsonl.gz", files.header_line(HEADER), line)
    _, samples = read_recording(path)
    with pytest.raises(RecordingFormatError, match=reason):
        list(samples)


def test_not_gzip_and_oversized_lines_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = tmp_path / "plain.jsonl.gz"
    plain.write_text("{}")
    with pytest.raises(RecordingFormatError, match="not a gzip file"):
        read_recording(plain)
    monkeypatch.setattr(files, "MAX_LINE_BYTES", 64)
    big = _gzip(tmp_path / "big.jsonl.gz", files.header_line(HEADER))
    with pytest.raises(RecordingFormatError, match="too large"):
        read_recording(big)


def test_a_truncated_recording_keeps_what_was_written(tmp_path: Path) -> None:
    path = tmp_path / "game.jsonl.gz"
    write(path, [Sample(float(t), LCU, LCU_PHASE, "InProgress") for t in range(200)])
    path.write_bytes(path.read_bytes()[:-40])  # a crash before the end of the file
    _, samples = read_recording(path)
    assert 0 < len(list(samples)) <= 200


# --- replay


def test_the_clock_follows_real_time_times_the_speed() -> None:
    clock = Clock()
    replay = ReplayClock(ReplaySpeed.TEN_TIMES, [0.0, 50.0, 100.0], clock)
    clock.now = 3.0
    assert replay.now() == 30.0
    clock.now = 60.0
    assert replay.now() == 100.0
    assert replay.finished


def test_the_instant_clock_moves_one_sample_per_poll() -> None:
    replay = ReplayClock(ReplaySpeed.INSTANT, [0.0, 2.0, 7.0])
    assert replay.now() == 0.0
    positions = []
    for _ in range(4):
        replay.poll()
        positions.append(replay.now())
    assert positions == [0.0, 2.0, 7.0, 7.0]
    assert replay.finished


async def test_sources_answer_with_the_latest_sample_at_the_clock() -> None:
    session = json.loads((FIXTURES / "lcu" / "champ_select_session.json").read_text())
    samples = [
        Sample(0.0, LCU, LCU_PHASE, "ChampSelect"),
        Sample(0.0, LCU, LCU_SESSION, session),
        Sample(5.0, LCU, LCU_PHASE, "InProgress"),
        Sample(5.0, LCU, LCU_SESSION, None, "no answer"),
        Sample(6.0, LIVE, LIVE_ALL_GAME_DATA, GAME),
        Sample(9.0, LIVE, LIVE_ALL_GAME_DATA, None, "no game"),
    ]
    clock = Clock()
    replay = ReplaySources(samples, ReplaySpeed.REAL_TIME, clock)
    assert await replay.gameflow_phase() == "ChampSelect"
    selected = await replay.champ_select()
    assert selected is not None
    assert selected.stage is SelectStage.BAN_PICK
    assert await replay.snapshot() is None  # no game sample yet
    clock.now = 6.5
    assert await replay.gameflow_phase() == "InProgress"
    assert await replay.champ_select() is None
    snapshot = await replay.snapshot()
    assert snapshot == to_snapshot(GAME)
    clock.now = 9.0
    assert await replay.snapshot() is None
    assert (replay.position_s, replay.duration_s, replay.finished) == (9.0, 9.0, True)


# --- anonymizer


def _named_game() -> dict[str, Any]:
    """The fixture with player 6 named after a champion that is in the game too."""
    renamed: dict[str, Any] = json.loads(json.dumps(GAME).replace("Canary Enemy6", "Annie"))
    renamed["allPlayers"][9]["championName"] = "Annie"
    return renamed


def test_anonymizing_replaces_every_name_and_keeps_the_game(tmp_path: Path) -> None:
    source, target = tmp_path / "raw.jsonl.gz", tmp_path / "anon.jsonl.gz"
    game = _named_game()
    write(source, [Sample(0.0, LIVE, LIVE_ALL_GAME_DATA, game)])
    anonymize_recording(source, target)
    header, samples = read_recording(target)
    assert header.anonymized
    (sample,) = list(samples)
    text = json.dumps(sample.data)
    assert "Canary" not in text
    assert "#CN" not in text
    data: dict[str, Any] = sample.data  # type: ignore[assignment]
    for person in [*data["allPlayers"], data["activePlayer"]]:
        for field in ("riotId", "riotIdGameName", "summonerName"):
            assert PLACEHOLDER.match(person[field]), person[field]
    assert data["allPlayers"][5]["riotIdGameName"] == "Player 6"
    assert data["allPlayers"][9]["championName"] == "Annie"  # a player named Annie changes no data
    # The same slots come out of the anonymized game as out of the original.
    original, anonymized = to_snapshot(game), to_snapshot(data)
    assert anonymized == original


def test_anonymizing_twice_keeps_the_placeholders(tmp_path: Path) -> None:
    once, twice = tmp_path / "once.jsonl.gz", tmp_path / "twice.jsonl.gz"
    anonymize_recording(SYNTHETIC, once)
    anonymize_recording(once, twice)
    assert lines(once)[1:] == lines(twice)[1:]


# --- folder


def test_the_folder_creates_named_files_and_refuses_paths(tmp_path: Path) -> None:
    folder = RecordingFolder(tmp_path)
    first, second = folder.create(HEADER), folder.create(HEADER)
    assert first.file_name == "wardlight-20261206-000000.jsonl.gz"
    assert second.file_name == "wardlight-20261206-000000-2.jsonl.gz"
    first.close(0.0)
    second.close(0.0)
    for bad in ("../secrets.json.jsonl.gz", "a/b.jsonl.gz", "x.json", "..jsonl.gz"):
        with pytest.raises(ValueError, match="not a recording file name"):
            folder.path_of(bad)
    folder.delete(first.file_name)
    folder.delete(first.file_name)  # already gone: fine
    assert not folder.path_of(first.file_name).exists()


def test_the_folder_anonymizes_next_to_the_original(tmp_path: Path) -> None:
    folder = RecordingFolder(tmp_path)
    original = folder.create(HEADER)
    original.write(Sample(0.0, LIVE, LIVE_ALL_GAME_DATA, GAME))
    original.close(0.0)
    name, size = folder.anonymize(original.file_name)
    assert name == "wardlight-20261206-000000.anonymized.jsonl.gz"
    assert folder.path_of(name).stat().st_size == size


async def test_the_synthetic_fixture_replays_a_whole_game() -> None:
    header, samples = read_recording(SYNTHETIC)
    assert header.anonymized
    replay = ReplaySources(samples, ReplaySpeed.INSTANT)
    seen: list[str | None] = []
    while not replay.finished:
        phase = await replay.gameflow_phase()
        if not seen or seen[-1] != phase:
            seen.append(phase)
    assert seen == [
        "ChampSelect",
        "GameStart",
        "InProgress",
        "WaitingForStats",
        "EndOfGame",
        "Lobby",
    ]
