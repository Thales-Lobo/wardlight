# Testing and quality

What is tested, how, and which gates CI enforces. Commands are in [`CLAUDE.md`](../CLAUDE.md) and
`pyproject.toml` (poethepoet tasks). A PR that adds a kind of test or changes a gate updates this file.

## 1. Principles

- **No network, no game.** Tests use recordings and fixtures in `tests/fixtures/`. pytest runs with
  sockets disabled except loopback (pytest-socket); HTTP calls go through injected `httpx2` clients
  backed by `httpx2.MockTransport` (ADR 0008).
- **Fixtures are anonymized.** A test scans every fixture for identity fields and fails on real-looking
  values (`tests/unit/test_fixtures.py`: every recording is marked anonymized and every name is a
  placeholder; recording format in [`ARCHITECTURE.md`](ARCHITECTURE.md#12-recording-format-v1)).
  Synthetic sources use `Canary` names, so a guardrail test can prove none gets through.
- **Deterministic.** Time comes from an injected clock (or freezegun); randomness is seeded; property tests
  are derandomized in CI (Hypothesis `ci` profile, fast-check fixed seed) and explore new cases locally.
- **Policy is tested.** Every feature that runs during a match ships guardrail tests with forbidden
  examples ([`RIOT_POLICY.md`](RIOT_POLICY.md)).

## 2. Test pyramid

| Level | Where | What | Tools |
|---|---|---|---|
| Unit | `tests/unit/` | All of `domain/` (metrics, rules, lifecycle, routing, pricing, guardrails) and application use cases with fake ports | pytest, Hypothesis (property tests for metrics), polyfactory |
| Contract | `tests/contract/` | Each outbound adapter against recorded payloads; Live Client models against the game's OpenAPI spec (`/swagger/v3/openapi.json`, captured once per recording: every field read must be declared; runs on each recording fixture that has the spec); Riot API models against recorded match-v5 responses | pytest, `httpx2.MockTransport` |
| Integration | `tests/integration/` | FastAPI app + SQLite (temp file) + adapters wired by `bootstrap` with mocked HTTP transports; migrations up from empty | pytest, FastAPI `TestClient` |
| Frontend unit | `web/tests/` | Components (empty / loading / error states), hooks, formatting, API client; property tests for parsers of untrusted input (the SSE stream) | vitest, Testing Library, jsdom, fast-check |
| End-to-end | `web/e2e/` | Playwright against the Docker image running `serve --replay` on an anonymized recording: Game tab updates live, Post-game renders, System page shows checks | Playwright |
| Packaging smoke | CI on `windows-latest` | The PyInstaller sidecar starts, prints its ready line, `/api/health` answers 200 with the token and 401 without | PowerShell + Python |

## 3. Coverage gates (CI fails below)

| Scope | Minimum |
|---|---|
| `src/wardlight/domain/` | 90 % lines + branches |
| Backend overall (`src/wardlight/`) | 80 % |
| Frontend (`web/src/`, excluding generated `schema.d.ts`) | 70 % |

## 4. LLM evaluations

`wardlight eval` (also under Settings > Developer) runs an offline suite over anonymized recorded games
in `tests/fixtures/evals/`. For each feature × provider × model × prompt version it reports:

- JSON validity rate (schema passes on first try, after retry);
- guardrail pass rate (live and pre-game text);
- grounding rate: every number in the output exists in the input context (formatting-tolerant);
- allow-list violations (item, champion, rune IDs not in Data Dragon);
- latency p50 / p95, input / output / cache tokens, cost in USD.

Results are written to `<data>/evals/<timestamp>.json` plus a Markdown summary. CI runs the suite
with a deterministic stub provider (tests the harness, scoring and fallbacks). Locally it runs real
models (Ollama, and Claude when a key exists). Uses: choosing default models per hardware tier,
catching prompt regressions. **Any prompt change bumps the prompt version, runs the evals and pastes
the summary in the PR.**

## 5. Static checks (all in `uv run poe check` and CI)

| Area | Checks |
|---|---|
| Python | ruff (lint incl. `C901` max complexity 10, format), mypy (strict for `domain` and `application`, standard elsewhere), import-linter (layer contracts) |
| Frontend | eslint (typescript-eslint strict, react-hooks, boundaries), `tsc --noEmit`, prettier, generated OpenAPI types up to date |
| Rust shell | `cargo fmt --check`, `cargo clippy -D warnings` |
| Supply chain | pip-audit (uv export), `pnpm audit --prod`, Dependabot security alerts and updates, actions pinned by SHA, zizmor, CodeQL, OpenSSF Scorecard |
| Secrets | gitleaks (pre-commit + CI), GitHub secret scanning with push protection |
| Docs | markdownlint-cli2, lychee link check |
| Sizes | frontend bundle budget (fails), Docker image and Windows installer sizes (reported in the job summary, fail above budget) |

## 6. Performance budgets

Measured by tests marked `perf` (replay of a fixture game) and by CI size reports.

| Budget | Target | How |
|---|---|---|
| Live Client poll → event on SSE stream | p95 ≤ 250 ms | replay test with timestamps at poll and at SSE client |
| Per-tick processing in the watcher | p95 ≤ 20 ms | replay test |
| Full replay of a recorded game, `instant` mode | ≤ 30 s in CI | e2e job timer |
| Post-game metrics for one match | ≤ 500 ms | unit benchmark on fixture timeline |
| Sidecar ready after launch (cold) | ≤ 5 s | packaging smoke test |
| Sidecar memory in game (without the LLM) | ≤ 250 MB RSS | System page metric; replay test |
| Frontend initial JS (gzip) | ≤ 250 KB | build step script |
| Docker image (uncompressed) | ≤ 400 MB | CI report |
| Windows installer | ≤ 120 MB | CI report |

## 7. Runtime metrics

The System page shows, per source, poll latency and error rate, plus event-to-UI latency, LLM latency /
tokens / cost, app CPU and RAM, and database size. An optional Prometheus endpoint
(`WARDLIGHT_METRICS_ENABLED=true` → `GET /metrics`, token-protected like the API) is off by default.

Implemented (#17): polls, errors, last and average latency (exponential average) and the last error
per source, kept by the watcher; CPU and resident memory of the backend (psutil); database file size
and uptime (`GET /api/system/runtime`, the Runtime card, refreshed every 5 s). `/metrics` exposes
`wardlight_source_polls_total`, `wardlight_source_errors_total`, `wardlight_source_latency_seconds`,
`wardlight_process_cpu_percent`, `wardlight_process_resident_memory_bytes`,
`wardlight_database_bytes` and `wardlight_uptime_seconds`. Event-to-UI and LLM figures join with the
features that produce them (M3, M5).
