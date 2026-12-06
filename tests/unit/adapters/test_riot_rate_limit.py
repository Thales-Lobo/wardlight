import asyncio

import pytest
from hypothesis import given
from hypothesis import strategies as st

from wardlight.adapters.outbound.riot_api.rate_limit import (
    DEFAULT_APP_WINDOWS,
    MARGIN_S,
    RateLimits,
    SlidingLog,
    Window,
    parse_windows,
)


class FakeTime:
    """A clock that only moves when someone sleeps."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("20:1,100:120", (Window(20, 1), Window(100, 120))),
        (" 2000:60 ", (Window(2000, 60),)),
        ("20:1,bad,0:5,5:0,-1:2,100:120", (Window(20, 1), Window(100, 120))),
        ("", ()),
        (None, ()),
    ],
)
def test_limit_headers_are_parsed(header: str | None, expected: tuple[Window, ...]) -> None:
    assert parse_windows(header) == expected


def test_a_full_window_waits_until_its_oldest_request_expires() -> None:
    log = SlidingLog((Window(2, 10),))
    log.record(0.0)
    log.record(3.0)
    assert log.delay(5.0) == pytest.approx(5.0 + MARGIN_S)
    assert log.delay(10.0 + MARGIN_S) == 0.0
    log.record(11.0)
    assert log.delay(11.0) == pytest.approx(2.0 + MARGIN_S)  # 3.0 + 10 - 11


def test_a_pause_holds_every_request() -> None:
    log = SlidingLog()
    log.pause(30.0)
    log.pause(10.0)  # an earlier end never shortens a pause
    assert log.delay(12.0) == pytest.approx(18.0)
    assert log.delay(30.0) == 0.0


@given(
    st.lists(st.floats(min_value=0.0, max_value=5.0), min_size=1, max_size=60),
    st.sampled_from([(Window(3, 1),), (Window(5, 2), Window(8, 6)), DEFAULT_APP_WINDOWS]),
)
def test_requests_sent_through_the_log_never_exceed_any_window(
    gaps: list[float], windows: tuple[Window, ...]
) -> None:
    log = SlidingLog(windows)
    now, sent = 0.0, []
    for gap in gaps:
        now += gap
        now += log.delay(now)
        log.record(now)
        sent.append(now)
    for window in windows:
        for start in sent:
            in_window = [t for t in sent if start <= t < start + window.seconds]
            assert len(in_window) <= window.limit


async def test_acquire_waits_for_room_in_the_app_and_method_limits() -> None:
    time = FakeTime()
    limits = RateLimits(clock=time.clock, sleep=time.sleep)
    limits.update("europe", "match", {"X-App-Rate-Limit": "2:10", "X-Method-Rate-Limit": "1:4"})
    await limits.acquire("europe", "match")
    await limits.acquire("europe", "match")  # the method allows one per 4 s
    assert time.now == pytest.approx(4.0 + MARGIN_S)
    await limits.acquire("europe", "timeline")  # another method, but the app allows 2 per 10 s
    assert time.now == pytest.approx(10.0 + MARGIN_S)


async def test_routing_values_have_separate_limits() -> None:
    time = FakeTime()
    limits = RateLimits(clock=time.clock, sleep=time.sleep)
    limits.update("europe", "match", {"X-App-Rate-Limit": "1:10"})
    await limits.acquire("europe", "match")
    await limits.acquire("americas", "match")
    assert time.slept == []


async def test_a_429_pauses_the_limit_riot_names() -> None:
    time = FakeTime()
    limits = RateLimits(clock=time.clock, sleep=time.sleep)
    limits.pause("europe", "match", 5.0, "method")
    await limits.acquire("europe", "timeline")  # another method is not paused
    assert time.now == 0.0
    await limits.acquire("europe", "match")
    assert time.now == pytest.approx(5.0)
    limits.pause("europe", "match", 7.0, "application")
    await limits.acquire("europe", "timeline")
    assert time.now == pytest.approx(12.0)


async def test_requests_of_one_routing_value_go_out_in_order() -> None:
    time = FakeTime()
    limits = RateLimits(clock=time.clock, sleep=time.sleep)
    limits.update("europe", "match", {"X-App-Rate-Limit": "1:1"})
    order: list[int] = []

    async def request(number: int) -> None:
        await limits.acquire("europe", "match")
        order.append(number)

    await asyncio.gather(*(request(number) for number in range(5)))
    assert order == list(range(5))
    assert time.now == pytest.approx(4 * (1 + MARGIN_S))
