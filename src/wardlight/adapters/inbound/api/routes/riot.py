"""`/api/riot/key`: whether the Riot API key works, and a check on demand (docs/SPEC.md §5.3)."""

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field

from wardlight.application.riot import RiotGateway, RiotKeyStatus
from wardlight.domain.riot import RiotKeyState


class RiotKeyOut(BaseModel):
    """What the UI shows about the Riot API key (never the key)."""

    state: RiotKeyState
    checked_at: datetime | None = Field(description="When Riot last answered about this key")
    detail: str | None = Field(description="Why the last check could not finish")


def _out(status: RiotKeyStatus) -> RiotKeyOut:
    return RiotKeyOut(state=status.state, checked_at=status.checked_at, detail=status.detail)


def build_router(riot: RiotGateway) -> APIRouter:
    """Router for the Riot key endpoints."""
    router = APIRouter(prefix="/riot", tags=["riot"])

    @router.get("/key", operation_id="getRiotKey")
    def get_key() -> RiotKeyOut:  # sync: reading the credential store blocks
        return _out(riot.key_status())

    @router.post("/key/check", operation_id="checkRiotKey")
    async def check_key() -> RiotKeyOut:
        return _out(await riot.check_key())

    return router
