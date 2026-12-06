from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from tenacity import wait_none

from wardlight.adapters.outbound.riot_api.client import MAX_ATTEMPTS, RiotApiClient
from wardlight.adapters.outbound.riot_api.rate_limit import RateLimits
from wardlight.domain.errors import (
    AuthError,
    InvalidPayloadError,
    NotFoundError,
    RateLimitedError,
    SourceUnavailableError,
)
from wardlight.domain.riot import (
    InvalidRiotReferenceError,
    Platform,
    RiotAccount,
    RiotId,
)

KEY = "RGAPI-canary00-0000-0000-0000-000000000000"
PUUID = "p" * 78
MATCH_ID = "EUW1_7000000001"
ACCOUNT = {"puuid": PUUID, "gameName": "Canary Player", "tagLine": "CNR1"}
MATCH: dict[str, Any] = {
    "metadata": {"dataVersion": "2", "matchId": MATCH_ID, "participants": [PUUID]},
    "info": {"gameDuration": 1805, "participants": [{"puuid": PUUID, "win": True}]},
}

type Handler = Callable[[httpx2.Request], httpx2.Response]


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


class Riot:
    """A fake Riot API that records requests and answers from a script or a handler."""

    def __init__(self, handler: Handler) -> None:
        self.handler = handler
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.handler(request)


def answers(*responses: httpx2.Response) -> Handler:
    queue = list(responses)
    return lambda _: queue.pop(0)


def make(handler: Handler, key: str | None = KEY) -> tuple[RiotApiClient, Riot, FakeTime]:
    riot = Riot(handler)
    time = FakeTime()

    async def read_key() -> str | None:
        return key

    client = RiotApiClient(
        httpx2.AsyncClient(transport=httpx2.MockTransport(riot)),
        read_key,
        limits=RateLimits(clock=time.clock, sleep=time.sleep),
        retry_wait=wait_none(),
    )
    return client, riot, time


def ok(payload: object, **headers: str) -> httpx2.Response:
    return httpx2.Response(200, json=payload, headers=headers)


# --- requests


async def test_account_lookup_uses_the_account_region_and_encodes_the_riot_id() -> None:
    client, riot, _ = make(answers(ok(ACCOUNT)))
    account = await client.account(RiotId("Canary Ünï/?", "CNR1"), Platform.OC1)
    assert account == RiotAccount(PUUID, RiotId("Canary Player", "CNR1"))
    (request,) = riot.requests
    assert request.url.host == "asia.api.riotgames.com"  # SEA platforms use ASIA for accounts
    assert request.url.raw_path.decode() == (
        "/riot/account/v1/accounts/by-riot-id/Canary%20%C3%9Cn%C3%AF%2F%3F/CNR1"
    )
    assert request.headers["X-Riot-Token"] == KEY
    assert KEY not in str(request.url)


async def test_match_ids_and_matches_use_the_match_region() -> None:
    client, riot, _ = make(answers(ok([MATCH_ID, "EUW1_7000000000"]), ok(MATCH), ok(MATCH)))
    ids = await client.match_ids(PUUID, Platform.EUW1, start=20, count=50)
    assert ids == [MATCH_ID, "EUW1_7000000000"]
    assert await client.match(MATCH_ID) == MATCH
    assert await client.timeline(MATCH_ID) == MATCH
    urls = [str(r.url) for r in riot.requests]
    assert urls == [
        f"https://europe.api.riotgames.com/lol/match/v5/matches/by-puuid/{PUUID}/ids?start=20&count=50",
        f"https://europe.api.riotgames.com/lol/match/v5/matches/{MATCH_ID}",
        f"https://europe.api.riotgames.com/lol/match/v5/matches/{MATCH_ID}/timeline",
    ]


async def test_the_platform_status_checks_the_key_on_a_platform_host() -> None:
    client, riot, _ = make(answers(ok({"id": "EUW1", "name": "EU West", "incidents": []})))
    await client.platform_status(Platform.EUW1)
    assert str(riot.requests[0].url) == "https://euw1.api.riotgames.com/lol/status/v4/platform-data"


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.match_ids("not/a puuid", Platform.EUW1),
        lambda c: c.match("../../account"),
        lambda c: c.match("ZZ9_123"),  # not a platform
    ],
)
async def test_malformed_references_are_refused_before_any_request(
    call: Callable[[RiotApiClient], Any],
) -> None:
    client, riot, _ = make(answers())
    with pytest.raises(InvalidRiotReferenceError):
        await call(client)
    assert riot.requests == []


async def test_page_bounds_are_checked() -> None:
    client, _, _ = make(answers())
    with pytest.raises(ValueError, match="count"):
        await client.match_ids(PUUID, Platform.EUW1, count=101)


# --- keys and errors


async def test_no_key_means_no_request() -> None:
    client, riot, _ = make(answers(), key=None)
    with pytest.raises(AuthError, match="no Riot API key"):
        await client.platform_status(Platform.EUW1)
    assert riot.requests == []


@pytest.mark.parametrize("status", [401, 403])
async def test_a_refused_key_is_an_auth_error_and_never_retried(status: int) -> None:
    client, riot, _ = make(
        answers(httpx2.Response(status, json={"status": {"message": "Forbidden"}}))
    )
    with pytest.raises(AuthError, match=f"HTTP {status}") as error:
        await client.match(MATCH_ID)
    assert len(riot.requests) == 1
    assert KEY not in str(error.value)


async def test_a_match_not_published_yet_is_not_found() -> None:
    client, _, _ = make(answers(httpx2.Response(404)))
    with pytest.raises(NotFoundError):
        await client.match(MATCH_ID)


async def test_transient_failures_are_retried() -> None:
    def flaky() -> Handler:
        calls = iter(range(10))

        def handler(request: httpx2.Request) -> httpx2.Response:
            if next(calls) == 0:
                raise httpx2.ConnectError("down", request=request)
            return httpx2.Response(503) if len(riot.requests) == 2 else ok(MATCH)

        return handler

    client, riot, _ = make(flaky())
    assert await client.match(MATCH_ID) == MATCH
    assert len(riot.requests) == MAX_ATTEMPTS


@pytest.mark.parametrize(
    ("handler", "reason"),
    [
        (lambda _: httpx2.Response(502), "match: HTTP 502"),
        (
            lambda request: (_ for _ in ()).throw(httpx2.ReadTimeout("slow", request=request)),
            "match: no answer in time",
        ),
        (lambda _: httpx2.Response(400), "match: HTTP 400"),
    ],
)
async def test_failures_end_as_source_unavailable(handler: Handler, reason: str) -> None:
    client, _, _ = make(handler)
    with pytest.raises(SourceUnavailableError, match=reason) as error:
        await client.match(MATCH_ID)
    assert PUUID not in str(error.value)


async def test_a_short_429_is_waited_for_and_retried() -> None:
    limited = httpx2.Response(429, headers={"Retry-After": "3", "X-Rate-Limit-Type": "application"})
    client, riot, time = make(answers(limited, ok(MATCH)))
    assert await client.match(MATCH_ID) == MATCH
    assert len(riot.requests) == 2
    assert time.now >= 3.0


async def test_a_long_429_is_returned_to_the_caller_and_holds_later_requests() -> None:
    limited = httpx2.Response(429, headers={"Retry-After": "90", "X-Rate-Limit-Type": "method"})
    client, riot, time = make(answers(limited, ok(MATCH)))
    with pytest.raises(RateLimitedError) as error:
        await client.match(MATCH_ID)
    assert error.value.retry_after_s == 90
    assert time.now == 0.0
    await client.match(MATCH_ID)
    assert time.now >= 90.0
    assert len(riot.requests) == 2


async def test_announced_limits_replace_the_defaults() -> None:
    headers = {"X-App-Rate-Limit": "1:10", "X-Method-Rate-Limit": "100:10"}
    client, _, time = make(answers(ok(MATCH, **headers), ok(MATCH, **headers)))
    await client.match(MATCH_ID)
    await client.match(MATCH_ID)
    assert time.now >= 10.0


@pytest.mark.parametrize(
    ("call", "payload", "what"),
    [
        (lambda c: c.account(RiotId("Canary", "CNR1"), Platform.EUW1), {"puuid": "x"}, "account"),
        (
            lambda c: c.account(RiotId("Canary", "CNR1"), Platform.EUW1),
            {**ACCOUNT, "tagLine": "!"},
            "account",
        ),
        (lambda c: c.match_ids(PUUID, Platform.EUW1), ["EUW1_1", "../x"], "match ids"),
        (lambda c: c.match(MATCH_ID), {"metadata": {}, "info": {}}, "match"),
        (lambda c: c.timeline(MATCH_ID), {**MATCH, "metadata": {"matchId": "EUW1_1"}}, "timeline"),
        (lambda c: c.platform_status(Platform.EUW1), [], "platform status"),
    ],
)
async def test_invalid_payloads_are_refused_without_echoing_values(
    call: Callable[[RiotApiClient], Any], payload: object, what: str
) -> None:
    client, _, _ = make(answers(ok(payload)))
    with pytest.raises(InvalidPayloadError, match=what) as error:
        await call(client)
    assert "Canary" not in str(error.value)
    assert "../x" not in str(error.value)


async def test_invalid_json_is_an_invalid_payload() -> None:
    client, _, _ = make(answers(httpx2.Response(200, content=b"<html>")))
    with pytest.raises(InvalidPayloadError, match="invalid JSON"):
        await client.match(MATCH_ID)
