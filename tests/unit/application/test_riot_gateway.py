from collections.abc import Mapping
from datetime import UTC, datetime

import pytest

from tests.unit.application.test_secret_store import OTHER_KEY, RIOT_KEY, FakeBackend
from wardlight.application.ports.storage import JsonValue
from wardlight.application.riot import FALLBACK_PLATFORM, RiotGateway, RiotKeyStatus
from wardlight.application.secrets import SecretStore
from wardlight.domain.accounts import Account
from wardlight.domain.errors import (
    AuthError,
    NotFoundError,
    RateLimitedError,
    SourceUnavailableError,
    WardlightError,
)
from wardlight.domain.riot import Platform, RiotAccount, RiotId, RiotKeyState
from wardlight.domain.secrets import SecretName, SecretSource

AT = datetime(2026, 12, 6, tzinfo=UTC)
PUUID = "p" * 78


class FakeRiot:
    """A Riot API that fails with `error` (when set) and records the platforms asked."""

    def __init__(self) -> None:
        self.error: WardlightError | None = None
        self.platforms: list[Platform] = []

    def _answer(self) -> None:
        if self.error is not None:
            raise self.error

    async def account(self, riot_id: RiotId, platform: Platform) -> RiotAccount:
        self._answer()
        return RiotAccount(PUUID, riot_id)

    async def match_ids(
        self, puuid: str, platform: Platform, *, start: int = 0, count: int = 20
    ) -> list[str]:
        self._answer()
        return [f"EUW1_{start + n}" for n in range(count)]

    async def match(self, match_id: str) -> Mapping[str, JsonValue]:
        self._answer()
        return {"metadata": {"matchId": match_id}}

    async def timeline(self, match_id: str) -> Mapping[str, JsonValue]:
        return await self.match(match_id)

    async def platform_status(self, platform: Platform) -> None:
        self.platforms.append(platform)
        self._answer()


class Accounts:
    def __init__(self, active: Account | None = None) -> None:
        self._active = active

    async def active(self) -> Account | None:
        return self._active


def make(
    key: str | None = RIOT_KEY, active: Account | None = None
) -> tuple[RiotGateway, FakeRiot, FakeBackend]:
    file = FakeBackend(SecretSource.FILE, writable=True, values={})
    if key is not None:
        file.values[SecretName.RIOT_API_KEY.value] = key
    secrets = SecretStore([file], on_secret_seen=lambda _: None)
    riot = FakeRiot()
    gateway = RiotGateway(riot, secrets, Accounts(active), now=lambda: AT)  # type: ignore[arg-type]
    return gateway, riot, file


async def test_without_a_key_nothing_is_asked() -> None:
    gateway, riot, _ = make(key=None)
    assert gateway.key_status() == RiotKeyStatus(RiotKeyState.MISSING)
    assert await gateway.check_key() == RiotKeyStatus(RiotKeyState.MISSING)
    assert riot.platforms == []


async def test_a_key_is_unchecked_until_riot_answers() -> None:
    gateway, riot, _ = make()
    assert gateway.key_status().state is RiotKeyState.UNCHECKED
    assert await gateway.check_key() == RiotKeyStatus(RiotKeyState.VALID, AT)
    assert riot.platforms == [FALLBACK_PLATFORM]


async def test_the_check_uses_the_active_accounts_platform() -> None:
    account = Account(RiotId("Canary", "CNR1"), Platform.KR, created_at=AT, active=True)
    gateway, riot, _ = make(active=account)
    await gateway.check_key()
    assert riot.platforms == [Platform.KR]


async def test_a_refused_key_is_rejected_until_a_new_key_is_set() -> None:
    gateway, riot, file = make()
    riot.error = AuthError("Riot API", "HTTP 403")
    with pytest.raises(AuthError):
        await gateway.match("EUW1_1")
    assert gateway.key_status() == RiotKeyStatus(RiotKeyState.REJECTED, AT)
    assert (await gateway.check_key()).state is RiotKeyState.REJECTED
    file.values[SecretName.RIOT_API_KEY.value] = OTHER_KEY  # pasted in the UI
    assert gateway.key_status().state is RiotKeyState.UNCHECKED
    riot.error = None
    assert (await gateway.check_key()).state is RiotKeyState.VALID


async def test_any_answer_past_the_key_check_proves_the_key() -> None:
    gateway, riot, _ = make()
    riot.error = NotFoundError("not published yet")
    with pytest.raises(NotFoundError):
        await gateway.timeline("EUW1_1")
    assert gateway.key_status().state is RiotKeyState.VALID


@pytest.mark.parametrize(
    "error",
    [SourceUnavailableError("Riot API", "no answer in time"), RateLimitedError("Riot API", 90)],
)
async def test_a_check_that_cannot_finish_keeps_the_state_and_says_why(
    error: WardlightError,
) -> None:
    gateway, riot, _ = make()
    await gateway.check_key()
    riot.error = error
    status = await gateway.check_key()
    assert status == RiotKeyStatus(RiotKeyState.VALID, AT, str(error))
    riot.error = None
    assert await gateway.check_key() == RiotKeyStatus(RiotKeyState.VALID, AT)


async def test_calls_pass_through() -> None:
    gateway, _, _ = make()
    account = await gateway.account(RiotId("Canary", "CNR1"), Platform.EUW1)
    assert account.puuid == PUUID
    assert await gateway.match_ids(PUUID, Platform.EUW1, start=3, count=2) == ["EUW1_3", "EUW1_4"]
    assert await gateway.match("EUW1_9") == {"metadata": {"matchId": "EUW1_9"}}
    assert gateway.key_status().state is RiotKeyState.VALID
