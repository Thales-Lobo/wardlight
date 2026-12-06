"""Replay: both game sources answering from a recording (ADR 0007).

Each source answers with its latest sample at or before the replay clock, mapped by the same
functions as a live game (`to_phase`, `to_champ_select`, `to_snapshot`), so nothing above the ports
can tell a replay from a real game. Samples are kept compressed in memory and parsed when asked.
At 1x and 10x the clock follows real time; at "instant" it moves to the next sample at each poll.
"""

import bisect
import json
import time
import zlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from wardlight.adapters.outbound.lcu.models import to_champ_select, to_phase
from wardlight.adapters.outbound.live_client.models import to_snapshot
from wardlight.domain.champ_select import ChampSelect
from wardlight.domain.live_game import LiveSnapshot
from wardlight.domain.recording import (
    LCU_PHASE,
    LCU_SESSION,
    LIVE_ALL_GAME_DATA,
    ReplaySpeed,
    Sample,
    SampleSource,
)


@dataclass(slots=True)
class _Track:
    """The samples of one endpoint, in time order, with their data compressed."""

    times: list[float] = field(default_factory=list)
    data: list[bytes | None] = field(default_factory=list)

    def add(self, sample: Sample) -> None:
        packed = None if sample.data is None else zlib.compress(json.dumps(sample.data).encode(), 1)
        self.times.append(sample.t)
        self.data.append(packed)

    def at(self, t: float) -> object | None:
        """The data of the latest sample at or before `t` (None before the first one)."""
        index = bisect.bisect_right(self.times, t) - 1
        packed = self.data[index] if index >= 0 else None
        return None if packed is None else json.loads(zlib.decompress(packed))


class ReplayClock:
    """Replay time: real time times the speed, or one sample per poll at "instant"."""

    def __init__(
        self,
        speed: ReplaySpeed,
        sample_times: list[float],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._factor = speed.factor
        self._times = sample_times
        self._clock = clock
        self._started = clock()
        self._index = -1
        self.duration_s = sample_times[-1] if sample_times else 0.0

    def now(self) -> float:
        """The replay position in seconds."""
        if self._factor is None:
            return self._times[self._index] if self._index >= 0 else 0.0
        return min((self._clock() - self._started) * self._factor, self.duration_s)

    def poll(self) -> None:
        """A poll began: at "instant", move to the next sample time."""
        if self._factor is None and self._index < len(self._times) - 1:
            self._index += 1

    @property
    def finished(self) -> bool:
        """The clock reached the last sample."""
        return self.now() >= self.duration_s


class ReplaySources:
    """`LeagueClientSource` and `LiveGameSource` over a recording."""

    def __init__(
        self,
        samples: Iterable[Sample],
        speed: ReplaySpeed,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._tracks: dict[tuple[SampleSource, str], _Track] = {}
        times: set[float] = set()
        for sample in sorted(samples, key=lambda s: s.t):
            self._tracks.setdefault((sample.source, sample.endpoint), _Track()).add(sample)
            times.add(sample.t)
        self._clock = ReplayClock(speed, sorted(times), clock)

    @property
    def position_s(self) -> float:
        """Where the replay clock is."""
        return self._clock.now()

    @property
    def duration_s(self) -> float:
        """The recording's length."""
        return self._clock.duration_s

    @property
    def finished(self) -> bool:
        """The clock reached the end of the recording."""
        return self._clock.finished

    async def gameflow_phase(self) -> str | None:
        """The recorded client phase (the watcher asks first: each call is a new poll)."""
        self._clock.poll()
        data = self._data(SampleSource.LCU, LCU_PHASE)
        return None if data is None else to_phase(data)

    async def champ_select(self) -> ChampSelect | None:
        """The recorded champion select session."""
        data = self._data(SampleSource.LCU, LCU_SESSION)
        return None if data is None else to_champ_select(data)

    async def snapshot(self) -> LiveSnapshot | None:
        """The recorded game snapshot."""
        data = self._data(SampleSource.LIVE_CLIENT, LIVE_ALL_GAME_DATA)
        return None if data is None else to_snapshot(data)

    def _data(self, source: SampleSource, endpoint: str) -> object | None:
        track = self._tracks.get((source, endpoint))
        return None if track is None else track.at(self._clock.now())
