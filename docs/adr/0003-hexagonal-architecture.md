# ADR 0003: Hexagonal architecture with one composition root and a typed event bus

- Date: 2026-11-29
- Status: accepted

## Context

Wardlight talks to many external systems (Live Client, LCU, Riot API, Data Dragon, three LLM providers,
SQLite, OS keyring), must run identically against recordings and against a real game, and keeps its
coaching logic testable without network or game. Pre-game, live and post-game features react to the
same lifecycle but must not depend on each other.

## Decision

- Ports and adapters: `domain/` (pure, stdlib only), `application/` (use cases and `typing.Protocol`
  ports), `adapters/inbound` (FastAPI, SSE, CLI) and `adapters/outbound` (all I/O).
- One composition root (`bootstrap.py`) wires everything with constructor injection; no service
  locators, global singletons or hidden state. One typed `Settings` object read once at startup.
- A typed in-process event bus (frozen dataclass events, per-subscriber bounded queues) carries the
  game lifecycle, so features subscribe instead of calling each other.
- Adapters translate external failures into domain errors; every outbound call has timeouts, retries
  with backoff and (for the Riot API) rate limiting.
- Boundaries are enforced in CI: import-linter (backend) and eslint-plugin-boundaries (frontend feature
  folders). The frontend's API types are generated from FastAPI's OpenAPI schema.
- Replay mode is just another pair of adapters behind the same ports.

## Alternatives considered

- **Classic layered "services" package** (the original layout): simpler, but nothing stopped services
  from importing HTTP or DB code directly, which made replay and testing leak I/O concerns.
- **A DI framework** (dependency-injector, lagom): adds a dependency and indirection; one explicit
  composition function is enough at this size.
- **An external message broker:** unnecessary for one process.

## Consequences

- More small modules and explicit wiring code; in exchange, every use case is testable with fakes and
  replay needs no special cases.
- Domain types are plain dataclasses, so adapters map Pydantic payload models into them.
