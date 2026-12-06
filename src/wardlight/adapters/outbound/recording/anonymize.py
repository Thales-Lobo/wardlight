"""Anonymize a recording before it becomes a fixture or leaves the machine (ADR 0007).

Every player's Riot ID, game name, tag line and summoner name becomes a stable placeholder
(`Player 1#WL01`… in the order the game lists players, so team-ordered) in the fields that hold
names: the player list, the active player, and the events' name fields (`KillerName`, `Assisters`…).
Event fields this version does not know may hold free text, so names inside them are replaced too.
Elsewhere only those fields: a blind search and replace would also rewrite champion or item names
when a player is named after one. League client samples are already reduced to their allow-list
(no identities) when recorded.
"""

import re
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from wardlight.adapters.outbound.recording.files import GzipRecordingFile, read_recording
from wardlight.domain.recording import LIVE_ALL_GAME_DATA, Sample, SampleSource

PLACEHOLDER = re.compile(r"^Player \d{1,2}(#WL\d{2})?$")
"""What an anonymized player name looks like (fixtures are checked against it)."""
_FULL_NAME_FIELDS = ("riotId", "summonerName")
_GAME_NAME = "riotIdGameName"
_TAG_LINE = "riotIdTagLine"
_EVENT_NAME_FIELDS = frozenset({"KillerName", "VictimName", "Acer", "Recipient"})
_EVENT_LIST_FIELDS = frozenset({"Assisters"})
_EVENT_DATA_FIELDS = frozenset(
    {"EventName", "DragonType", "TurretKilled", "InhibKilled", "Result", "AcingTeam", "Stolen"}
)
_MIN_NAME = 3
AMBIGUOUS = 0
"""Number used for a bare game name that two players share (it names no one, as in the game)."""


def _players(data: object) -> list[dict[str, object]]:
    if not isinstance(data, dict):
        return []
    players = data.get("allPlayers")
    return [p for p in players if isinstance(p, dict)] if isinstance(players, list) else []


def _events(data: object) -> list[dict[str, object]]:
    events = data.get("events") if isinstance(data, dict) else None
    listed = events.get("Events") if isinstance(events, dict) else None
    return [e for e in listed if isinstance(e, dict)] if isinstance(listed, list) else []


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _placeholder(number: int, *, full: bool) -> str:
    return f"Player {number}#WL{number:02d}" if full else f"Player {number}"


class Names:
    """Players numbered by their full Riot ID, in the order the game first lists them."""

    def __init__(self) -> None:
        self._numbers: dict[str, int] = {}
        self._game_names: dict[str, set[int]] = {}
        self._count = 0

    def learn(self, data: object) -> None:
        """Number the players of one `allgamedata` payload (players already seen keep theirs)."""
        for player in _players(data):
            full = [name for name in map(_text, map(player.get, _FULL_NAME_FIELDS)) if name]
            number = next((self._numbers[name] for name in full if name in self._numbers), None)
            if number is None:
                self._count += 1
                number = self._count
            for name in full:
                self._numbers.setdefault(name, number)
            if game_name := _text(player.get(_GAME_NAME)):
                self._game_names.setdefault(game_name, set()).add(number)

    def number(self, name: str) -> int | None:
        """The player a name refers to; `AMBIGUOUS` for a shared game name; None for no player."""
        if name in self._numbers:
            return self._numbers[name]
        numbers = self._game_names.get(name)
        if not numbers:
            return None
        return next(iter(numbers)) if len(numbers) == 1 else AMBIGUOUS

    def apply(self, data: object) -> object:
        """An `allgamedata` payload with every name field replaced (other data is untouched)."""
        if not isinstance(data, dict):
            return data
        for person in [*_players(data), data.get("activePlayer")]:
            if isinstance(person, dict):
                self._person(person)
        for event in _events(data):
            for key, value in event.items():
                if key in _EVENT_NAME_FIELDS and isinstance(value, str):
                    event[key] = self._name(value)
                elif key in _EVENT_LIST_FIELDS and isinstance(value, list):
                    event[key] = [self._name(v) if isinstance(v, str) else v for v in value]
                elif key not in _EVENT_DATA_FIELDS and isinstance(value, str):
                    event[key] = self._free_text(value)
        return data

    def _free_text(self, text: str) -> str:
        """Text that may mention players: each known name inside it becomes its placeholder."""
        for name in sorted(self._known(), key=len, reverse=True):
            if len(name) >= _MIN_NAME and name in text:
                text = text.replace(name, self._name(name))
        return text

    def _known(self) -> list[str]:
        return [*self._numbers, *self._game_names]

    def _name(self, name: str) -> str:
        number = self.number(name)
        return name if number is None else _placeholder(number, full="#" in name)

    def _person(self, person: dict[str, object]) -> None:
        names = [_text(person.get(field)) for field in (*_FULL_NAME_FIELDS, _GAME_NAME)]
        number = next((n for n in map(self.number, filter(None, names)) if n), AMBIGUOUS)
        for field in _FULL_NAME_FIELDS:
            if name := _text(person.get(field)):
                person[field] = _placeholder(number, full="#" in name)
        if _text(person.get(_GAME_NAME)):
            person[_GAME_NAME] = _placeholder(number, full=False)
        if _text(person.get(_TAG_LINE)):
            person[_TAG_LINE] = f"WL{number:02d}"


def _learned(samples: Iterable[Sample]) -> Names:
    names = Names()
    for sample in samples:
        if sample.source is SampleSource.LIVE_CLIENT and sample.endpoint == LIVE_ALL_GAME_DATA:
            names.learn(sample.data)
    return names


def anonymize_recording(source: Path, target: Path) -> int:
    """Write an anonymized copy of `source` to `target`; returns its size in bytes."""
    _, first_pass = read_recording(source)
    names = _learned(first_pass)
    header, samples = read_recording(source)
    copy = GzipRecordingFile(target, replace(header, anonymized=True))
    last = 0.0
    try:
        for sample in samples:
            data = sample.data
            if sample.source is SampleSource.LIVE_CLIENT and sample.endpoint == LIVE_ALL_GAME_DATA:
                data = names.apply(data)
            copy.write(replace(sample, data=data))
            last = sample.t
    finally:
        size = copy.close(last)
    return size
