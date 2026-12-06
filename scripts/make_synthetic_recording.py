"""Build `tests/fixtures/recordings/synthetic_game.jsonl.gz` from the synthetic source fixtures.

A short game, champion select to lobby, so replay can be developed and tested without League of
Legends (ADR 0007). It replays the LCU session fixture through champion select, then 60 Live Client
samples of the `allgamedata` fixture whose clock advances 15 game seconds per sample (events appear
when their time comes), the nexus falling, and post-game. The result is anonymized like any
fixture. Deterministic: the same inputs give the same bytes. Usage:
`uv run python scripts/make_synthetic_recording.py`
"""

import copy
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from wardlight.adapters.outbound.lcu.models import allow_listed_session
from wardlight.adapters.outbound.recording.anonymize import anonymize_recording
from wardlight.adapters.outbound.recording.files import GzipRecordingFile
from wardlight.domain.recording import (
    LCU_PHASE,
    LCU_SESSION,
    LIVE_ALL_GAME_DATA,
    RecordingHeader,
    Sample,
    SampleSource,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
TARGET = FIXTURES / "recordings" / "synthetic_game.jsonl.gz"
CREATED_AT = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)
GAME_SAMPLES = 60
GAME_SECONDS_PER_SAMPLE = 15.0
LCU, LIVE = SampleSource.LCU, SampleSource.LIVE_CLIENT


def _load(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def _session(stage: str) -> dict[str, object]:
    session = _load(FIXTURES / "lcu" / "champ_select_session.json")
    session["timer"]["phase"] = stage
    return allow_listed_session(session)


def _game(game_time: float, *, ended: bool = False) -> dict[str, Any]:
    game = copy.deepcopy(_load(FIXTURES / "live_client" / "allgamedata.json"))
    game["gameData"]["gameTime"] = game_time
    events = [e for e in game["events"]["Events"] if _time(e) <= game_time]
    if ended:
        events.append(
            {"EventID": 99, "EventName": "GameEnd", "EventTime": game_time, "Result": "Win"}
        )
    game["events"]["Events"] = events
    return game


def _time(event: dict[str, Any]) -> float:
    value = event.get("EventTime")
    return float(value) if isinstance(value, int | float) else 0.0


def samples() -> list[Sample]:
    """The synthetic game, in time order."""
    out = [
        Sample(0.0, LCU, LCU_PHASE, "ChampSelect"),
        Sample(0.0, LCU, LCU_SESSION, _session("PLANNING")),
        Sample(4.0, LCU, LCU_SESSION, _session("BAN_PICK")),
        Sample(9.0, LCU, LCU_SESSION, _session("FINALIZATION")),
        Sample(14.0, LCU, LCU_PHASE, "GameStart"),
        Sample(14.0, LCU, LCU_SESSION, None, "no answer"),
        Sample(14.0, LIVE, LIVE_ALL_GAME_DATA, None, "no game"),
        Sample(16.0, LCU, LCU_PHASE, "InProgress"),
        Sample(18.0, LIVE, LIVE_ALL_GAME_DATA, _game(0.0)),
    ]
    for index in range(GAME_SAMPLES):
        game_time = (index + 1) * GAME_SECONDS_PER_SAMPLE
        out.append(Sample(20.0 + index, LIVE, LIVE_ALL_GAME_DATA, _game(game_time)))
    end = 20.0 + GAME_SAMPLES
    last_time = GAME_SAMPLES * GAME_SECONDS_PER_SAMPLE + 5
    out += [
        Sample(end, LIVE, LIVE_ALL_GAME_DATA, _game(last_time, ended=True)),
        Sample(end + 1, LIVE, LIVE_ALL_GAME_DATA, _game(last_time + 1, ended=True)),
        Sample(end + 3, LIVE, LIVE_ALL_GAME_DATA, None, "no game"),
        Sample(end + 3, LCU, LCU_PHASE, "WaitingForStats"),
        Sample(end + 6, LCU, LCU_PHASE, "EndOfGame"),
        Sample(end + 15, LCU, LCU_PHASE, "Lobby"),
    ]
    return out


def main() -> None:
    """Write the raw recording to a temporary file, then its anonymized copy to the fixture."""
    header = RecordingHeader(CREATED_AT, app_version="synthetic", poll_interval_s=1.0)
    with tempfile.TemporaryDirectory() as folder:
        raw = Path(folder) / "raw.jsonl.gz"
        file = GzipRecordingFile(raw, header)
        recorded = samples()
        for sample in recorded:
            file.write(sample)
        file.close(recorded[-1].t)
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        size = anonymize_recording(raw, TARGET)
    print(f"wrote {TARGET.relative_to(ROOT)} ({size} bytes)")


if __name__ == "__main__":
    main()
