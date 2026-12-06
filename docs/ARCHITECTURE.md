# Architecture

How Wardlight is built. Product behavior lives in [`SPEC.md`](SPEC.md); tests and quality gates in
[`TESTING.md`](TESTING.md); runtime and packaging in [`DEPLOYMENT.md`](DEPLOYMENT.md). Keep this file
current: a PR that changes structure, ports, data formats or the schema updates it.

## 1. Big picture

```mermaid
flowchart TB
  subgraph PC["Player's computer"]
    subgraph Desktop["Desktop app"]
      Shell["Tauri shell (Rust)<br/>window · tray · updater · sidecar supervisor"]
      UI["React UI (webview)"]
      subgraph Backend["Python backend (sidecar, Docker or native)"]
        Inbound["Inbound adapters<br/>FastAPI · SSE · CLI"]
        App["Application<br/>use cases · LLMRouter · game watcher · event bus"]
        Domain["Domain (pure)<br/>metrics · rules · guardrails · lifecycle"]
        Outbound["Outbound adapters<br/>game APIs · Riot API · Data Dragon · LLMs · SQLite · secrets"]
      end
    end
    Game["League game<br/>Live Client Data API"]
    Client["League client<br/>LCU"]
    Ollama["Ollama (local models)"]
  end
  Riot["Riot API · Data Dragon"]
  Cloud["Claude or OpenAI-compatible API"]

  Shell -- "starts it, token on stdin" --> Backend
  UI -- "HTTP + SSE, Bearer token" --> Inbound
  Inbound --> App --> Domain
  Outbound -. "implements ports" .-> App
  Outbound --> Game & Client & Ollama & Riot & Cloud
```

One Python process (FastAPI + asyncio background tasks) does all the work. The same backend runs in
three hosts: as the desktop app's sidecar (primary for users), in Docker (development, CI end-to-end,
self-hosting) and natively (`uv run wardlight serve`, development). The React UI is identical in all of
them; only how it finds the API differs (section 7).

## 2. Layers and dependency rule

Ports and adapters (hexagonal). Dependencies point inward only:
`adapters → application → domain`. `bootstrap.py` is the only module that knows every concrete class.

```mermaid
flowchart LR
  subgraph Inbound["adapters/inbound"]
    API["FastAPI routes · SSE"]
    CLI["typer CLI"]
  end
  subgraph Application["application"]
    UseCases["use cases · LLMRouter · event bus"]
    Ports["ports (typing.Protocol)"]
  end
  Domain["domain<br/>pure, stdlib only"]
  subgraph Outbound["adapters/outbound"]
    Adapters["Live Client · LCU · Riot API · Data Dragon<br/>LLM providers · storage · secrets · recording"]
  end
  Bootstrap["bootstrap.py<br/>composition root"]

  API --> UseCases
  CLI --> UseCases
  UseCases --> Ports
  UseCases --> Domain
  Adapters -- implements --> Ports
  Adapters --> Domain
  Bootstrap -. wires .-> Inbound
  Bootstrap -. wires .-> Application
  Bootstrap -. wires .-> Outbound
```

| Layer | Package | May import | Must not import |
|---|---|---|---|
| Domain | `wardlight.domain` | stdlib only | anything else (no pydantic, httpx2, fastapi, sqlmodel, structlog) |
| Application | `wardlight.application` | domain, pydantic (DTOs and LLM output schemas) | adapters, fastapi, httpx2, sqlmodel, typer, anthropic, keyring |
| Outbound adapters | `wardlight.adapters.outbound` | application ports, domain, I/O libraries | inbound adapters |
| Inbound adapters | `wardlight.adapters.inbound` | application, domain, fastapi, typer | outbound adapters |
| Composition root | `wardlight.bootstrap` | everything | — |
| Configuration | `wardlight.config` | pydantic-settings | other wardlight packages |

Enforced in CI by import-linter contracts in `pyproject.toml` (layers, forbidden third-party imports in
`domain` and `application`, independence of inbound and outbound adapters).

### Domain (`domain/`)

Pure functions and immutable `@dataclass(frozen=True, slots=True)` types: identifiers (`Platform`,
`Region`, `RiotId`, `MatchId`), lifecycle (`GamePhase` and the transition function), match and timeline
models, metrics, benchmark math, focus-point rules, guardrails, pricing math, and domain errors.
No I/O, no clocks (time is passed in), no randomness.

### Application (`application/`)

- `ports/`: `typing.Protocol` interfaces the use cases depend on. Implemented: `LeagueClientSource`
  (LCU), `LiveGameSource` (Live Client), `CatalogSource` (Data Dragon), `SecretBackend`, repositories
  (`AccountRepository`, `SettingsRepository`, `RecordingRepository`) and `RawResponseStore`. Planned
  with their features: `RiotApiPort`, `LlmProviderPort`, `MatchRepository`, `LlmCallRepository`,
  `RecordingSinkPort`, `SystemProbePort`.
- `events.py` and `bus.py`: the typed in-process event bus (section 5).
- Use cases (one module each): watch the game, record, replay, run the doctor, import matches, compute
  the post-game report, build the game plan, live read, weekly review, manage local models.
- `llm/`: `LLMRouter`, prompt assembly, output schemas, validation and fallback (section 6).

### Adapters (`adapters/`)

- `inbound/api/`: FastAPI app factory, routers per feature, SSE stream, auth middleware, static files.
  Routes translate HTTP to use-case calls; no business logic.
- `inbound/cli/`: typer app (`serve`, `doctor`, `setup`, `record`, `replay`, `models`, `benchmarks`,
  `eval`, `healthcheck`, `openapi`). Development and CI only: every user-facing feature is in the UI.
- `outbound/`: one subpackage per external system. Each adapter translates external payloads into
  domain types and external failures into domain errors (section 8).

### Composition root (`bootstrap.py`)

`build_app(settings) -> App` constructs every adapter and use case with constructor injection and
returns the object graph the inbound adapters use. No service locators, no global singletons, no
module-level state. Tests build the same graph with fakes.

### Configuration (`config.py`)

One typed `Settings` object (pydantic-settings, prefix `WARDLIGHT_`). Read once at startup by the
entry point and passed to `build_app`. Nothing else reads environment variables. Secrets are not
settings: they come from the secret store (section 9). Every variable is documented in `.env.example`.

## 3. Source layout

```text
src/wardlight/
  domain/           pure model, metrics, rules, guardrails, lifecycle, routing, pricing, errors
  application/      ports/, events.py, bus.py, llm/, one module per use case
  adapters/
    inbound/        api/ (FastAPI, SSE, auth), cli/ (typer)
    outbound/       live_client/, lcu/, game/ (their TLS), riot_api/, ddragon/,
                    llm/ (ollama, anthropic, openai_compat), system/ (disk, process, routes),
                    storage/ (SQLModel models, repositories, alembic/), secrets/, recording/, system/
  prompts/          one versioned prompt file per feature
  bootstrap.py      composition root
  config.py         Settings
  __main__.py       `python -m wardlight`
web/                React UI (section 7)
desktop/            Tauri shell (section 10)
packaging/          PyInstaller spec and sidecar build scripts
certs/              riotgames.pem (Riot root CA) + SOURCE.md
config/             non-secret defaults (local-models.yaml)
data/benchmarks/    bundled benchmark datasets
tests/              unit/, contract/, integration/, e2e/, fixtures/
```

## 4. Game lifecycle

State machine `IDLE → CHAMP_SELECT → LOADING → IN_GAME → POST_GAME → IDLE`, implemented as a pure
function `next_phase(current, observation) -> GamePhase` in `domain/lifecycle.py`. The `GameWatcher`
use case polls the sources, builds an `Observation` and publishes events on change.

```mermaid
stateDiagram-v2
  [*] --> IDLE
  IDLE --> CHAMP_SELECT: LCU ChampSelect
  CHAMP_SELECT --> IDLE: dodge or back to lobby
  CHAMP_SELECT --> LOADING: GameStart
  LOADING --> IN_GAME: Live Client answers, game time above 0
  LOADING --> IDLE: game aborted
  IDLE --> IN_GAME: no LCU, Live Client answers
  IN_GAME --> POST_GAME: GameEnd event, or Live Client down
  POST_GAME --> IDLE: new lobby or timeout
```

| LCU gameflow phase | Live Client | Phase |
|---|---|---|
| `None`, `Lobby`, `Matchmaking`, `ReadyCheck` | down | `IDLE` (or stays `POST_GAME` until a new lobby or a timeout) |
| `ChampSelect` | down | `CHAMP_SELECT` |
| `GameStart`, `InProgress`, `Reconnect` | down or `gameTime == 0` | `LOADING` |
| any | answering, `gameTime > 0` | `IN_GAME` |
| any | answering with a `GameEnd` event (end screen) | `POST_GAME` |
| `WaitingForStats`, `PreEndOfGame`, `EndOfGame` | down | `POST_GAME` |

The LCU is the primary source; when it is unavailable, Live Client availability alone drives
`IDLE ↔ IN_GAME → POST_GAME`. The Live Client is not asked while the LCU says no game can run (home,
lobby, champion select). In game, up to three missed Live Client polls in a row
(`LIVE_GRACE_POLLS`) count as the same game, so a stall never ends a match; a source that fails
reads as "not answering" for that poll and is logged once per outage.

### Main flows

Features react to events and never call each other; results reach the UI through SSE.

Champion select → pre-game plan:

```mermaid
sequenceDiagram
  autonumber
  participant LCU as League client (LCU)
  participant W as Game watcher
  participant Bus as Event bus
  participant P as Pre-game planner
  participant R as LLMRouter
  participant UI as UI (SSE)
  LCU->>W: champion select session (poll)
  W->>Bus: PhaseChanged, ChampSelectUpdated
  Bus->>P: ChampSelectUpdated
  P->>P: context from Data Dragon, benchmarks and profile
  P->>R: run(pregame, context)
  R-->>P: validated plan, or deterministic fallback
  P->>Bus: PlanReady
  Bus->>UI: Game tab shows the plan
```

Live tick → live read:

```mermaid
sequenceDiagram
  autonumber
  participant G as Game (Live Client Data)
  participant W as Game watcher
  participant Bus as Event bus
  participant L as Live coach
  participant R as LLMRouter
  participant UI as UI (SSE)
  loop every poll
    G->>W: game snapshot
    W->>Bus: LiveTick
    Bus->>L: LiveTick (oldest dropped when the queue is full)
    L->>L: pace metrics (pure) and refresh policy
  end
  opt refresh due (event or interval, SPEC §8.4)
    L->>R: run(live, numeric state and allow-lists)
    R-->>L: 2–3 options with reasons, guardrails checked
    L->>Bus: LiveReadUpdated
    Bus->>UI: live card
  end
```

Game end → review:

```mermaid
sequenceDiagram
  autonumber
  participant W as Game watcher
  participant Bus as Event bus
  participant I as Match importer
  participant Riot as Riot API
  participant V as Post-game reviewer
  participant R as LLMRouter
  participant UI as UI (SSE)
  W->>Bus: GameEnded
  Bus->>I: GameEnded
  loop until match-v5 publishes the match (backoff)
    I->>Riot: match by id
  end
  I->>Riot: timeline
  I->>Bus: MatchAvailable
  Bus->>V: MatchAvailable
  V->>V: metrics against benchmarks and baseline (pure)
  V->>R: run(review, metrics and allow-lists)
  R-->>V: validated review, or deterministic fallback
  V->>Bus: ReviewReady
  Bus->>UI: Post-game tab and notification
```

## 5. Event bus

Typed, in-process, asyncio. Events are frozen dataclasses in `application/events.py`:
`PhaseChanged`, `ChampSelectUpdated`, `GameStarted`, `LiveTick` (one snapshot per poll), `LiveEvent`
(kills, objectives, items), `GameEnded`, `MatchAvailable`, `SecretStatusChanged`, `BudgetExceeded`, and
the feature results `PlanReady`, `LiveReadUpdated` and `ReviewReady`.

- `bus.subscribe(EventType, handler)` registers an async handler; `bus.publish(event)` fans out.
- Each subscriber has its own bounded queue and task, so a slow subscriber never blocks the watcher.
  When a `LiveTick` queue is full the oldest tick is dropped (ticks are snapshots); other events never drop.
- Handler errors are logged with context and never propagate to the publisher.
- Pre-game, live, post-game, recorder, SSE and the desktop tray status are all subscribers; they never
  call each other.
- Implemented in `application/bus.py` (`subscribe` for handlers, `stream` for bounded SSE queues) and
  `application/events.py`; event types are added with the feature that publishes them. Handlers of
  `SNAPSHOT_EVENTS` (`LiveTick`) get a queue of `SNAPSHOT_QUEUE_SIZE` that drops the oldest tick;
  other handlers never miss an event. The `GameWatcher` (`application/watcher.py`) polls
  `LeagueClientSource` (`adapters/outbound/lcu/`) and `LiveGameSource`
  (`adapters/outbound/live_client/`) once per poll interval, applies `next_phase` and publishes
  `PhaseChanged`, plus one `GameStarted`/`GameEnded` per match; while in champion select it also
  reads the session and publishes `ChampSelectUpdated` once per change (the payload is
  `domain/champ_select.py`, which has no identity fields); while in game it publishes one `LiveTick`
  per fresh snapshot (`domain/live_game.py`, players as slots, no names).
- `GET /api/events` streams `phase` events over SSE (the current phase first, then each change). The
  UI reads it with `fetch` streaming (`shared/api/events.ts`) and shows the phase in the top bar;
  limits are in [`SECURITY_MODEL.md`](SECURITY_MODEL.md) (B6).

## 6. LLM

`LLMRouter.run(feature, context) -> ValidatedResult[T]` is the only way to call a model:

1. resolve provider and model from the per-feature setting; apply the monthly budget (over budget →
   local provider and a `BudgetExceeded` event the UI shows);
2. render the versioned prompt for the feature with a context built by code (profile, Data Dragon
   allow-lists, numeric game state);
3. call the provider through `LlmProviderPort` (Ollama `/api/chat` with a JSON schema; Anthropic
   Messages API with structured output and prompt caching; OpenAI-compatible `/v1/chat/completions`);
4. validate: Pydantic schema, IDs inside the allow-lists, guardrails (`domain/guardrails.py`), grounding
   (every number in the output exists in the input); on failure retry once, then return the
   deterministic fallback;
5. record one `llm_calls` row per attempt with the real `usage` tokens (incl. cache), USD cost from
   the price table, latency, prompt version and match id.

Providers never see secrets other than their own API key, and the context builder never includes
secrets or hidden-player data.

## 7. Frontend (`web/`)

```text
web/src/
  app/              shell: providers, router, layout (top bar, tabs, footer), keyboard shortcuts
  features/
    game/ postgame/ progress/ costs/ settings/ system/
  shared/
    ui/             Card (empty/loading/error), MetricTile, StateChip, OptionCard, ...
    api/            schema.d.ts (generated), client.ts (openapi-fetch + auth), sse.ts, query keys
    i18n/           i18next setup; strings live in web/locales/<lang>/*.json
    lib/            formatting (numbers, time, currency), small pure helpers
```

- Feature folders depend on `shared/` only; `shared/` depends on nothing in `features/`; features do
  not import each other; `app/` composes features; `src/main.tsx` is the only composition entry
  point. Enforced by `eslint-plugin-boundaries`. Frontend tests live in `web/tests/`.
- Types come from FastAPI's OpenAPI schema (`uv run poe openapi` → `openapi-typescript`), and calls go
  through `openapi-fetch`. zod validates the few payloads that do not come from our API (SSE event
  data, `localStorage`). CI fails if the generated schema is stale.
- Server state lives in TanStack Query; components render state, they do not compute coaching logic.
- API discovery: in the desktop app the UI asks the shell (`invoke("backend_info")`) for the API base
  URL and token; in a browser it uses its own origin with no token (or the LAN token the user entered).
- SSE: `GET /api/events` consumed with `fetch` streaming (so the `Authorization` header works).

## 8. Errors, timeouts and retries

- Domain errors live in `domain/errors.py` (base `WardlightError`): `SourceUnavailableError`,
  `AuthError` (Riot 401/403), `RateLimitedError(retry_after)`, `NotFoundError`, `InvalidPayloadError`,
  `BudgetExceededError`, `ValidationFailedError`.
- Every outbound adapter receives an `httpx2.AsyncClient` through its constructor (tests inject one
  backed by `httpx2.MockTransport`), sets explicit timeouts, retries transient failures with
  exponential backoff and jitter (tenacity), and translates `httpx2` and status errors
  into domain errors. No bare `except`; no adapter lets a third-party exception escape.
- The Riot API adapter has a rate-limited queue per routing value that honors `X-App-Rate-Limit`,
  `X-Method-Rate-Limit` and `Retry-After` (`adapters/outbound/riot_api/rate_limit.py`): one sliding
  log of send times per application limit (routing value) and per method limit, starting from the
  development key limits (20 per second, 100 per 2 minutes) and replaced by the limits each response
  announces. Requests wait in one FIFO queue per routing value until every window has room. A `429`
  pauses the limit it names; a pause up to 10 s is waited for and retried, a longer one reaches the
  caller as `RateLimitedError`. Timeouts, connection errors and `5xx` are retried up to three
  attempts with exponential backoff and jitter; `401`/`403` become `AuthError` and are never retried.
- Background tasks catch, log and continue; the UI shows each card's own error state.

## 9. Security mechanisms

Assets, trust boundaries, threats and the rules every change follows are in
[`SECURITY_MODEL.md`](SECURITY_MODEL.md); this section only describes how the pieces fit.

- **Binding:** the backend listens on `127.0.0.1` only. LAN access is opt-in and always requires a token.
- **Desktop:** the shell starts the sidecar with `--port 0 --token-stdin`; the sidecar reads a 256-bit
  per-launch token from stdin, binds a free port and prints `WARDLIGHT_READY {"port": N}`. Only the
  webview receives the token (through a Tauri command). Every `/api` request must carry
  `Authorization: Bearer <token>`; CORS allows only the Tauri origins.
- **Browser/Docker:** strict `Host` header allow-list (blocks DNS rebinding); cross-site requests
  refused on API paths (`Origin`, `Sec-Fetch-Site`) and on every state-changing request; no CORS;
  security headers (CSP with `frame-ancestors 'none'`) on every response; LAN mode needs a token of
  32+ characters, and repeated failures get `429`. Access decisions use the normalised path.
- **Secrets:** `application/secrets.py` `SecretStore` over `SecretBackend` ports
  (`adapters/outbound/secrets/`): environment (`WARDLIGHT_<NAME>`, `WARDLIGHT_<NAME>_FILE`) and Docker
  secrets (`/run/secrets/wardlight_<name>`), read-only and highest precedence; then the writable store,
  Windows Credential Manager through keyring (service `io.github.thales-lobo.wardlight`, desktop) or a
  `0600` `secrets.json` in the data dir (Docker, native). Native runs also read `.env`, as Compose does.
  `GET/PUT/DELETE /api/secrets` expose only the masked status; Settings > API keys uses them. Every
  value read or written is registered with the log redactor.
- **TLS to the game:** Live Client and LCU use certificates signed by Riot's "LoL Game Engineering
  Certificate Authority" (`certs/riotgames.pem`). Chain verification is always on; the host-name check
  is relaxed only where the certificate cannot match (LCU certificate CN is `rclient`; Live Client
  reached through a host name other than `127.0.0.1`). Verification is never disabled globally.
  `adapters/outbound/game/tls.py` builds the context (only `riotgames.pem` is trusted) and tells a
  rejected certificate apart from a refused connection: "not signed by Riot", or "does not name this
  host" when only the name failed.
  X.509 strict mode (default since Python 3.13) is off in that context only: the client's
  certificate has no Authority Key Identifier, so strict mode refuses it (found against a real
  client on 2026-12-06; regression test in `tests/integration/test_lcu_tls.py`).

## 10. Desktop shell (`desktop/`)

Tauri 2 (Rust). Thin by design: it starts and supervises the sidecar, owns the window and tray, and
relays OS features (autostart, notifications, updater, "open logs folder"). No business logic, no
game data. Details of window and tray behavior are in [`DESIGN.md`](DESIGN.md); packaging in
[`DEPLOYMENT.md`](DEPLOYMENT.md).

```mermaid
flowchart LR
  subgraph Windows["Windows (per-user install)"]
    subgraph App["Wardlight desktop app"]
      Shell["Tauri shell<br/>window · tray · single instance · autostart · updater"]
      Webview["WebView2<br/>bundled React UI"]
      Sidecar["wardlight-server.exe<br/>PyInstaller one-folder backend"]
    end
    Data[("Data dir<br/>SQLite · caches · recordings · logs")]
    Creds[("Windows Credential Manager<br/>API keys")]
    Ollama["Ollama for Windows<br/>127.0.0.1:11434"]
    LoL["League client and game<br/>LCU · Live Client :2999"]
  end
  GitHub["GitHub Releases<br/>signed updates"]

  Shell -- "spawns, token on stdin" --> Sidecar
  Sidecar -- "ready line with the port" --> Shell
  Shell -- "backend_info command" --> Webview
  Webview -- "HTTP + SSE on 127.0.0.1, Bearer token" --> Sidecar
  Sidecar --> Data
  Sidecar --> Creds
  Sidecar --> Ollama
  Sidecar --> LoL
  Shell -- "checks, verifies the signature, installs" --> GitHub
```

- The sidecar is the PyInstaller **one-folder** build of the backend, shipped as a bundle resource and
  spawned with `CREATE_NO_WINDOW`; its data dir is the app's local data dir
  (`%LOCALAPPDATA%\io.github.thales-lobo.wardlight`), so the uninstaller's "delete app data" option
  covers it.
- The shell restarts the sidecar on crash (exponential backoff up to 30 s) and stops it on Quit.
  `WARDLIGHT_SIDECAR` (development only) replaces the bundled executable with a command such as
  `uv run --project <repo> wardlight`.
- Logs: the shell writes `desktop.log` and the backend `wardlight.log`, both in `<data>/logs`
  (tray → Open logs folder). The backend's stderr is discarded; its stdout carries only the ready line.
- In the webview the UI uses a hash router (files come from the app bundle) and shows a "Starting…"
  state until `backend_info` answers.
- Tray status comes from the backend's `PhaseChanged` events over SSE.
- The webview may call only the app commands `backend_info` and `open_logs_folder` (declared in
  `build.rs`, granted in `capabilities/default.json`); plugins are driven from Rust. Navigation is
  limited to the bundled UI (`window::is_app_url`), new windows are refused, and the CSP allows no
  remote origin (rules in [`SECURITY_MODEL.md`](SECURITY_MODEL.md), B7).

## 11. Persistence

SQLite (one file in the data dir) through SQLModel, migrations with Alembic (`render_as_batch=True`),
applied automatically at startup. Raw Riot responses are stored as gzip JSON files under
`<data>/raw/{match_id}/` and referenced by path. Data Dragon files are cached as downloaded under
`<data>/ddragon/{version}/{locale}/` and icons under `<data>/ddragon/img/` (`adapters/outbound/ddragon/`,
used through `application/catalog.py` `CatalogService`, which picks the latest version, re-checks it
every 6 hours and falls back to the newest cached version offline).

- Engine: async SQLAlchemy with aiosqlite; every connection sets `foreign_keys=ON` and
  `busy_timeout=5000`. `Database.migrate()` turns on WAL (stored in the file) and runs Alembic
  synchronously in a worker thread from the API lifespan, so the server, and the desktop ready line,
  only start on a migrated database. A test checks that the migrations match the models.
- Repositories implement the ports in `application/ports/storage.py` (`AccountRepository`,
  `SettingsRepository`, `RecordingRepository`, `RawResponseStore`).
- The sidecar bundles the migration files as data and the async driver as a hidden import
  (`packaging/wardlight-server.spec`); the packaging smoke test checks that the database was migrated.

Tables are added in the milestone that needs them:

| Table | Columns (main) | Milestone |
|---|---|---|
| `accounts` | id, game_name, tag_line, platform, puuid, active, created_at | M1 |
| `settings` | key, value (JSON, not null; resetting deletes the row), updated_at | M1 |
| `recordings` | id, file_name, created_at, duration_s, game_version, anonymized, size_bytes | M1 |
| `matches` | match_id, account_id, platform, queue_id, game_version, started_at, duration_s, champion_id, team_position, win, raw_match_path, raw_timeline_path, imported_at | M2 |
| `match_metrics` | match_id, metric, minute (nullable), value | M2 |
| `deaths` | id, match_id, timestamp_ms, x, y, alone, under_enemy_tower, killer_champion_id, assists, team_lost (JSON) | M2 |
| `pricing` | id, provider, model, tier, input/output/cache_read/cache_write USD per MTok, effective_from | M3 |
| `llm_calls` | id, ts, feature, provider, model, prompt_version, input/output/cache_read/cache_write tokens, cost_usd, latency_ms, ok, error, match_id | M3 |
| `postgame_reports` | match_id, prompt_version, model, payload (JSON), created_at | M3 |
| `pregame_plans` | id, match_key, champion_id, opponent_id, payload (JSON), created_at | M4 |
| `live_reads` | id, match_key, game_time_s, trigger, payload (JSON), created_at | M5 |
| `sessions` | id, day, games, wins, losses, limits (JSON) | M6 |
| `profile_versions` | id, account_id, created_at, payload (JSON) | M6 |

## 12. Recording format (v1)

A recording is a gzip-compressed JSON Lines file (`.jsonl.gz`) in `<data>/recordings/`.

```jsonc
{"type":"header","format":"wardlight.recording","version":1,"created_at":"2026-11-29T21:00:00Z",
 "app_version":"0.1.0","game_version":"16.23.1","anonymized":false,"poll_interval_s":1.0}
{"type":"sample","t":0.0,"source":"lcu","endpoint":"gameflow-phase","status":200,"data":"ChampSelect"}
{"type":"sample","t":3.1,"source":"lcu","endpoint":"champ-select-session","status":200,"data":{...}}
{"type":"sample","t":95.0,"source":"live_client","endpoint":"allgamedata","status":200,"data":{...}}
{"type":"sample","t":96.0,"source":"live_client","endpoint":"allgamedata","status":null,"error":"unreachable"}
{"type":"footer","t":2051.4,"samples":1987}
```

- `t` is seconds since the recording started (monotonic clock). `status` is 200 when `data` holds the
  answer and null otherwise; `error` then says why (`no game`, `no answer`, or the domain error's
  name). The gzip header carries no file name or time, so the same samples give the same bytes.
- Live Client: `allgamedata` every poll (it already contains the event list), and the game's own
  `/swagger/v3/openapi.json` once per game (endpoint `openapi`) for the contract tests. LCU: gameflow
  phase and champion select session, written only when they change. The session is written in its
  raw shape but through the adapter's allow-list of fields, so no identity reaches a file.
- Recording (`application/recording.py`): the LCU and Live Client adapters send what they read to
  `GameRecorder` (their `SampleSink`) while recording is on. A file opens when the lifecycle leaves
  `IDLE`, starting with the latest answer of each source at `t` 0, and closes when it is back to
  `IDLE`; it is then indexed in `recordings`. Recording pauses during a replay.
- Replay (`adapters/outbound/recording/replay.py`, `application/replay.py`): `ReplaySources`
  implements `LeagueClientSource` and `LiveGameSource` from a recording and answers with the latest
  sample at or before the replay clock (`1x`, `10x`, or `instant`, one sample per poll), mapped by
  the same functions as a live game. The watcher reads `GameSources`, which switches between the
  real adapters and a replay at runtime (and polls at the replay's pace). Everything above the
  ports cannot tell replay from a real game; `tests/integration/test_record_replay.py` checks it.
- Reading is strict (a recording may come from someone else): format and major version first, then
  bounded line length, sample count and decompressed size. Samples are kept compressed in memory.
- The anonymizer replaces every player identity (Riot ID, game name, tag line, summoner name) with
  stable placeholders (`Player 1#WL01`…, numbered in the game's player order, so team-ordered) in
  the fields that hold names: the player list, the active player, the events' name fields, and
  free text in event fields it does not know. A bare game name two players share becomes
  `Player 0`, which names no one, as in the game. Other data is untouched (a player named after a
  champion changes no champion). It sets `anonymized: true`. Fixtures in `tests/fixtures/` must be
  anonymized; `tests/unit/test_fixtures.py` enforces it. `scripts/make_synthetic_recording.py`
  builds the synthetic game fixture.
- Version bumps are additive where possible; readers reject unknown major versions with a clear error.

## 13. Benchmarks format (v1)

```jsonc
{"format":"wardlight.benchmarks","version":1,"patch":"16.23","tier":"EMERALD","source":"builder",
 "generated_at":"2026-11-29T00:00:00Z","sample_matches":2000,
 "entries":[{"champion_id":7,"role":"MIDDLE","games":120,
             "metrics":{"cs":{"10":78.2,"15":121.0},"kp":{"10":0.35,"15":0.42}},
             "win_rate_by_length":{"0-25":0.52,"25-35":0.50,"35+":0.47},
             "loadouts":{
               "runes":[{"primary":8100,"secondary":8200,"perks":[8112,8143,8138,8135,8226,8237],
                         "shards":[5008,5008,5001],"games":64,"pick_rate":0.53,"win_rate":0.51}],
               "spells":[{"ids":[4,14],"games":90,"pick_rate":0.75,"win_rate":0.52}],
               "skill_order":[{"max":"QWE","first_levels":"QEWQ","games":70,"pick_rate":0.58,
                               "win_rate":0.51}]}}]}
```

`loadouts` lists the most picked options per champion, role and tier (rune IDs from `runesReforged.json`,
spell IDs from `summoner.json`, the keystone is the first primary perk). Win rates are shown only above a
minimum sample (20 games); below it the UI shows pick rate alone. The format is still v1: no dataset has
been published yet.

`patch` is the Data Dragon `major.minor` (Data Dragon `16.23.x` is in-game patch 26.23). Lookups fall
back champion+role+tier → champion+role (any tier) → personal baseline; a generic role-only target is
used only when nothing else exists, and the UI says which baseline it used.
