"""Recording and replay (Settings > Developer, ADR 0007).

`/api/recorder` turns recording on or off, `/api/recordings` lists, anonymizes and deletes
recordings, and `/api/replay` starts and stops a replay. Recordings are named by their file name in
the recordings folder, never by a path.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Path, Response
from pydantic import BaseModel, Field

from wardlight.application.ports.storage import RecordingInfo
from wardlight.application.recording import GameRecorder, RecorderStatus, Recordings
from wardlight.application.replay import ReplayService
from wardlight.domain.recording import ReplaySpeed

_FILE_NAME = r"^[A-Za-z0-9_.-]{1,96}\.jsonl\.gz$"
FileName = Annotated[str, Path(pattern=_FILE_NAME)]
_NO_CONTENT = 204


class RecordingOut(BaseModel):
    """A recorded game."""

    file_name: str
    created_at: datetime
    duration_s: float
    size_bytes: int
    anonymized: bool


class RecorderOut(BaseModel):
    """Whether games are recorded."""

    enabled: bool
    forced: bool = Field(
        description="Turned on by WARDLIGHT_RECORD_GAMES; the UI cannot turn it off"
    )
    file_name: str | None = Field(description="The recording being written")
    since: datetime | None


class RecorderIn(BaseModel):
    """Turn recording on or off."""

    enabled: bool


class ReplayIn(BaseModel):
    """Replay an indexed recording."""

    file_name: str = Field(pattern=_FILE_NAME)
    speed: ReplaySpeed = ReplaySpeed.REAL_TIME


class ReplayOut(BaseModel):
    """The running replay (`active` false when none runs)."""

    active: bool
    file_name: str | None = None
    speed: ReplaySpeed | None = None
    position_s: float = 0.0
    duration_s: float = 0.0
    finished: bool = False


def _recording(info: RecordingInfo) -> RecordingOut:
    return RecordingOut(
        file_name=info.file_name,
        created_at=info.created_at,
        duration_s=info.duration_s,
        size_bytes=info.size_bytes,
        anonymized=info.anonymized,
    )


def _recorder(status: RecorderStatus) -> RecorderOut:
    return RecorderOut(
        enabled=status.enabled,
        forced=status.forced,
        file_name=status.file_name,
        since=status.since,
    )


def _replay(service: ReplayService) -> ReplayOut:
    status = service.status()
    if status is None:
        return ReplayOut(active=False)
    return ReplayOut(
        active=True,
        file_name=status.label,
        speed=status.speed,
        position_s=status.position_s,
        duration_s=status.duration_s,
        finished=status.finished,
    )


def build_router(
    recorder: GameRecorder, recordings: Recordings, replay: ReplayService
) -> APIRouter:
    """Router for recording and replay."""
    router = APIRouter(tags=["recordings"])

    @router.get("/recorder", operation_id="getRecorder")
    def get_recorder() -> RecorderOut:
        return _recorder(recorder.status())

    @router.put("/recorder", operation_id="setRecorder")
    async def set_recorder(body: RecorderIn) -> RecorderOut:
        return _recorder(await recorder.set_enabled(enabled=body.enabled))

    @router.get("/recordings", operation_id="listRecordings")
    async def list_recordings() -> list[RecordingOut]:
        return [_recording(info) for info in await recordings.list()]

    @router.post("/recordings/{file_name}/anonymize", operation_id="anonymizeRecording")
    async def anonymize(file_name: FileName) -> RecordingOut:
        return _recording(await recordings.anonymize(file_name))

    @router.delete(
        "/recordings/{file_name}", operation_id="deleteRecording", status_code=_NO_CONTENT
    )
    async def delete(file_name: FileName) -> Response:
        await recordings.delete(file_name)
        return Response(status_code=_NO_CONTENT)

    @router.get("/replay", operation_id="getReplay")
    def get_replay() -> ReplayOut:
        return _replay(replay)

    @router.post("/replay", operation_id="startReplay")
    async def start_replay(body: ReplayIn) -> ReplayOut:
        await replay.start(body.file_name, body.speed)
        return _replay(replay)

    @router.delete("/replay", operation_id="stopReplay")
    def stop_replay() -> ReplayOut:
        replay.stop()
        return _replay(replay)

    return router
