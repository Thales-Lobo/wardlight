"""Live Client models against the game's own OpenAPI spec (docs/TESTING.md, contract tests).

A recording captures `/swagger/v3/openapi.json` once per game. For every recording fixture that has
it, each field the adapter reads must exist in the spec. The synthetic fixture has no spec: the
check runs on real recordings once one is committed (PLAN R4).
"""

from collections.abc import Iterator
from typing import Any

from pydantic import BaseModel

from tests.unit.test_fixtures import RECORDINGS
from wardlight.adapters.outbound.live_client import models
from wardlight.adapters.outbound.recording.files import read_recording
from wardlight.domain.recording import LIVE_SPEC

READ_MODELS: tuple[type[BaseModel], ...] = (
    models._Player,
    models._ActivePlayer,
    models._GameData,
    models._Scores,
    models._Item,
    models._Runes,
    models._Spells,
    models._FullRunes,
)


def fields_read() -> set[str]:
    """Payload field names the adapter reads (events are untyped in the spec and left out)."""
    return {
        info.alias or name for model in READ_MODELS for name, info in model.model_fields.items()
    }


def _properties(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "properties" and isinstance(value, dict):
                yield from value
            yield from _properties(value)
    elif isinstance(node, list):
        for item in node:
            yield from _properties(item)


def missing_from(spec: object) -> set[str]:
    """Fields the adapter reads that the spec does not declare anywhere."""
    return fields_read() - set(_properties(spec))


def test_the_check_finds_fields_the_spec_lacks() -> None:
    spec: dict[str, Any] = {
        "components": {"schemas": {"Player": {"properties": {"riotId": {}, "level": {}}}}}
    }
    missing = missing_from(spec)
    assert "riotId" not in missing
    assert {"rawChampionName", "gameTime", "currentGold"} <= missing


def test_recorded_specs_declare_every_field_read() -> None:
    for path in RECORDINGS:
        _, samples = read_recording(path)
        for sample in samples:
            if sample.endpoint == LIVE_SPEC and sample.data is not None:
                assert not missing_from(sample.data), (
                    f"{path.name}: {sorted(missing_from(sample.data))}"
                )
