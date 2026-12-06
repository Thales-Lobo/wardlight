# Recording fixtures

`synthetic_game.jsonl.gz` is **synthetic** and anonymized: built by
`uv run python scripts/make_synthetic_recording.py` from the synthetic LCU and Live Client fixtures
(`../lcu/`, `../live_client/`). It plays a short game: champion select (planning, ban and pick,
finalization), loading, 60 Live Client samples whose clock advances 15 game seconds per sample (the
fixture's events appear as their time comes), the nexus falling, post-game and back to the lobby.
It has no OpenAPI spec sample, so the Live Client contract test has nothing to check in it.

Real recordings go here only after `wardlight anonymize` (or Settings > Developer > Anonymize);
`tests/unit/test_fixtures.py` fails on any recording that is not marked anonymized or that holds a
name that is not a placeholder.
