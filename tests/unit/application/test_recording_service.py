from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest

from wardlight.application.events import PhaseChanged
from wardlight.application.ports.storage import JsonValue, RecordingInfo
from wardlight.application.recording import RECORD_GAMES_SETTING, GameRecorder, Recordings
from wardlight.domain.errors import NotFoundError
from wardlight.domain.lifecycle import GamePhase
from wardlight.domain.recording import (
    LCU_PHASE,
    LIVE_ALL_GAME_DATA,
    RecordingHeader,
    ReplaySpeed,
    Sample,
    SampleSource,
)

AT = datetime(2026, 12, 6, tzinfo=UTC)
LCU, LIVE = SampleSource.LCU, SampleSource.LIVE_CLIENT


@dataclass
class FakeFile:
    file_name: str
    samples: list[Sample] = field(default_factory=list)
    closed_at: float | None = None

    def write(self, sample: Sample) -> None:
        self.samples.append(sample)

    def close(self, duration_s: float) -> int:
        self.closed_at = duration_s
        return 1234


class FakeFiles:
    def __init__(self) -> None:
        self.created: list[FakeFile] = []
        self.headers: list[RecordingHeader] = []
        self.deleted: list[str] = []

    def create(self, header: RecordingHeader) -> FakeFile:
        self.headers.append(header)
        self.created.append(FakeFile(f"game-{len(self.created) + 1}.jsonl.gz"))
        return self.created[-1]

    def open_replay(self, path: Path, speed: ReplaySpeed) -> object:
        raise NotImplementedError

    def path_of(self, file_name: str) -> Path:
        return Path("/recordings") / file_name

    def anonymize(self, file_name: str) -> tuple[str, int]:
        return file_name.replace(".jsonl.gz", ".anonymized.jsonl.gz"), 99

    def delete(self, file_name: str) -> None:
        self.deleted.append(file_name)


class FakeRecordings:
    def __init__(self) -> None:
        self.items: list[RecordingInfo] = []

    async def add(self, recording: RecordingInfo) -> RecordingInfo:
        self.items.append(recording)
        return recording

    async def list(self) -> list[RecordingInfo]:
        return list(self.items)

    async def remove(self, file_name: str) -> None:
        self.items = [r for r in self.items if r.file_name != file_name]


class FakeSettings:
    def __init__(self, values: Mapping[str, JsonValue] | None = None) -> None:
        self.values = dict(values or {})

    async def get(self, key: str) -> JsonValue:
        return self.values.get(key)

    async def set(self, key: str, value: JsonValue) -> None:
        self.values[key] = value

    async def all(self) -> dict[str, JsonValue]:
        return dict(self.values)


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def make(
    *, forced: bool = False, stored: bool | None = None
) -> tuple[GameRecorder, FakeFiles, FakeRecordings, FakeSettings, Clock]:
    files, recordings, clock = FakeFiles(), FakeRecordings(), Clock()
    settings = FakeSettings({} if stored is None else {RECORD_GAMES_SETTING: stored})
    recorder = GameRecorder(
        files,  # type: ignore[arg-type]
        recordings,
        settings,
        app_version="1.0.0",
        poll_interval_s=1.0,
        forced=forced,
        clock=clock,
        now=lambda: AT,
    )
    return recorder, files, recordings, settings, clock


def phase(current: GamePhase) -> PhaseChanged:
    return PhaseChanged(previous=GamePhase.IDLE, current=current, at=AT)


async def test_off_by_default_and_nothing_is_recorded() -> None:
    recorder, files, _, _, _ = make()
    await recorder.load()
    assert not recorder.active
    recorder.record(LCU, LCU_PHASE, "ChampSelect")
    await recorder.on_phase(phase(GamePhase.CHAMP_SELECT))
    assert files.created == []


async def test_a_game_cycle_is_one_file_that_starts_with_the_current_state() -> None:
    recorder, files, recordings, _, clock = make(stored=True)
    await recorder.load()
    recorder.record(LCU, LCU_PHASE, "ChampSelect")  # read before the phase change is handled
    await recorder.on_phase(phase(GamePhase.CHAMP_SELECT))
    clock.now += 2
    recorder.record(LCU, LCU_PHASE, "ChampSelect")  # unchanged: not written again
    recorder.record(LCU, LCU_PHASE, "InProgress")
    recorder.record(LIVE, LIVE_ALL_GAME_DATA, {"gameData": {"gameTime": 1}})
    recorder.record(LIVE, LIVE_ALL_GAME_DATA, {"gameData": {"gameTime": 1}})  # every poll
    await recorder.on_phase(phase(GamePhase.IN_GAME))  # still the same cycle
    assert recorder.status().file_name == "game-1.jsonl.gz"
    assert recorder.status().since == AT
    clock.now += 3
    await recorder.on_phase(phase(GamePhase.IDLE))
    (file,) = files.created
    assert [(s.t, s.endpoint, s.data) for s in file.samples] == [
        (0.0, LCU_PHASE, "ChampSelect"),
        (2.0, LCU_PHASE, "InProgress"),
        (2.0, LIVE_ALL_GAME_DATA, {"gameData": {"gameTime": 1}}),
        (2.0, LIVE_ALL_GAME_DATA, {"gameData": {"gameTime": 1}}),
    ]
    assert file.closed_at == 5.0
    assert recordings.items == [RecordingInfo("game-1.jsonl.gz", AT, 5.0, 1234, False)]
    assert files.headers[0].app_version == "1.0.0"
    assert recorder.status().file_name is None


async def test_turning_off_closes_the_file_and_is_remembered() -> None:
    recorder, files, recordings, settings, _ = make()
    await recorder.set_enabled(enabled=True)
    await recorder.on_phase(phase(GamePhase.LOADING))
    status = await recorder.set_enabled(enabled=False)
    assert (status.enabled, status.file_name) == (False, None)
    assert files.created[0].closed_at is not None
    assert len(recordings.items) == 1
    assert settings.values[RECORD_GAMES_SETTING] is False


async def test_forced_recording_cannot_be_turned_off() -> None:
    recorder, _, _, _, _ = make(forced=True, stored=False)
    await recorder.load()
    status = await recorder.set_enabled(enabled=False)
    assert (status.enabled, status.forced, recorder.active) == (True, True, True)


async def test_a_replay_pauses_recording() -> None:
    recorder, files, _, _, _ = make(stored=True)
    await recorder.load()
    await recorder.on_phase(phase(GamePhase.CHAMP_SELECT))
    await recorder.pause()
    assert files.created[0].closed_at is not None
    assert not recorder.active
    await recorder.on_phase(phase(GamePhase.CHAMP_SELECT))
    assert len(files.created) == 1
    recorder.resume()
    assert recorder.active


async def test_recordings_are_listed_anonymized_and_deleted() -> None:
    files, index = FakeFiles(), FakeRecordings()
    recordings = Recordings(files, index)  # type: ignore[arg-type]
    await index.add(RecordingInfo("game-1.jsonl.gz", AT, 60.0, 1000, False))
    copy = await recordings.anonymize("game-1.jsonl.gz")
    assert copy == RecordingInfo("game-1.anonymized.jsonl.gz", AT, 60.0, 99, True)
    await recordings.anonymize("game-1.jsonl.gz")  # again: replaces the earlier copy
    assert [r.file_name for r in await recordings.list()] == [
        "game-1.jsonl.gz",
        "game-1.anonymized.jsonl.gz",
    ]
    await recordings.delete("game-1.jsonl.gz")
    assert files.deleted == ["game-1.jsonl.gz"]
    with pytest.raises(NotFoundError):
        await recordings.delete("game-1.jsonl.gz")
