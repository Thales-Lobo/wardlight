# ADR 0007: Recording format v1 and replay through the same ports

- Date: 2026-11-29
- Status: accepted

## Context

Development and CI cannot depend on a running game. We need recordings of real matches that replay
deterministically, stay small, and can be anonymized for public fixtures.

## Decision

- Gzip JSON Lines (`.jsonl.gz`): a header line (format, version, app and game versions, anonymized
  flag, poll interval), one `sample` line per source response with a monotonic `t` offset, and a
  footer. Defined in `docs/ARCHITECTURE.md` §12.
- Record raw responses (not our parsed models), so recordings stay valid when our models change and
  contract tests can run on them.
- Live Client: `allgamedata` every poll (it includes events). LCU: gameflow phase and champion select
  session only when they change.
- Replay implements `LiveClientPort` and `LcuPort` from a recording and a replay clock (1×, 10×,
  instant). Nothing above the ports knows it is a replay.
- An anonymizer replaces identities consistently (including names inside events) and marks the file;
  a test rejects non-anonymized fixtures.

## Alternatives considered

- SQLite recordings: harder to diff and stream; no benefit.
- Recording only parsed models: smaller, but loses fields we may need later and breaks on model changes.
- HAR files: verbose and include headers (the LCU password in `Authorization`).

## Consequences

- A full game is roughly 2000 samples; gzip keeps it in the low megabytes.
- Unknown major versions are rejected with a clear message; minor additions are backward compatible.
