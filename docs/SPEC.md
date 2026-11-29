# Wardlight — Product Specification

Version 1 · 2026-11-29 · written against League of Legends patch 26.23.
Living document: when a decision changes, update this file and record why in `docs/adr/`.

## 1. Goal

Wardlight is a self-hosted, open-source AI coach for League of Legends. Any player can run it on their
own machine to get:

1. a **game plan before each match** (matchup, build with situational branches, personal focus points);
2. a **live read during the match** that adapts to the game, always phrased as options with reasons;
3. an **automatic post-game review** that compares the match with benchmarks and updates the player profile;
4. **progress tracking** over weeks (trends, champion pool, session habits);
5. **model choice per feature** (local model or Claude) with full **cost tracking and budgets**.

Once configured, the player opens Wardlight and plays. Nothing is copied or pasted by hand.

## 2. Users and scope

- Any League of Legends player, any role, any region. Nothing in the code or docs is tied to a specific
  account. Players can register several Riot accounts and switch the active one.
- Runs on the player's machine. The game runs on Windows or macOS; Wardlight runs either in Docker
  (default, see `docs/DEPLOYMENT.md`) or natively.
- The UI is a web app served locally (installable as a PWA). It works in any window size: a second
  monitor, a corner of the main screen, or minimized and checked between games.
- English UI by default, built with i18n from day one (strings in locale files). LLM output language is a
  user setting.

## 3. Coaching principles (they drive every feature)

1. **Options, not orders.** In-game advice shows 2–3 alternatives with the reason and when each applies.
   The player decides. This is also a Riot policy requirement (`docs/RIOT_POLICY.md`).
2. **Few points at a time.** At most 3 focus points per game.
3. **Data before opinion.** Every tip points to a real number or event
   ("KP at 10 min: 20%; LeBlanc Emerald average: 35%").
4. **Compare against the right baseline.** Benchmarks are per champion, role and rank tier. A generic
   "mid laner" target is never used when a champion-specific one exists.
5. **Readable at a glance.** The player looks for 1–2 seconds. Strong visual hierarchy.
6. **Outside the game matters too.** Long sessions and losing streaks are tracked; the app helps the
   player stop at the limits they chose.

## 4. Architecture

```
 League Client (LCU)  ─► game_watcher ─► client phase (lobby, champ select, in game, end of game)
 Live Client :2999    ─► live_engine  ─► live state + events ─► SSE ─► web UI (Game tab)
 Riot API (match-v5)  ─► postgame     ─► metrics (domain) ─► report ─► player profile
 Data Dragon          ─► catalog of items, champions, runes (per patch, cached)
                              │
                         LLMRouter ─► OllamaProvider | AnthropicProvider | OpenAICompatibleProvider
                              │
                         llm_calls (costs) ─► Models & Costs tab
```

- One Python process (FastAPI + asyncio background tasks). The frontend is a static build served by the
  backend. Ollama runs as its own container (or any reachable Ollama / OpenAI-compatible server).
- `game_watcher` is the central state machine:
  `IDLE → CHAMP_SELECT → LOADING → IN_GAME → POST_GAME → IDLE`.
  Primary source: client phase from the LCU. Fallback: polling the Live Client port.
- All host-specific addresses (Live Client URL, LCU lockfile path, Ollama URL) are configuration, with
  presets per runtime mode. See `docs/DEPLOYMENT.md`.
- Data directory: `/data` in Docker (named volume); platform user-data dir when native. Never inside the repo.

## 5. Data sources

### 5.1 Live Client Data API (in game, official, local)
- Default URL `https://127.0.0.1:2999`; in Docker Desktop `https://host.docker.internal:2999`. Configurable.
- Only exists while a match is running. Uses a Riot-signed certificate: verify against the Riot root
  certificate (`riotgames.pem`). When the host name is not `127.0.0.1`, keep chain verification and
  relax only the host-name check. Never disable verification globally.
- The game serves its own spec at `/swagger/v3/openapi.json`; generate or validate models from it.
- Main endpoints: `/liveclientdata/allgamedata`, `activeplayer`, `playerlist`, `eventdata`, `gamestats`.
- Provides: the player's stats, gold, level, abilities and runes; for every player: champion, team,
  position, items, scoreboard (kills, deaths, assists, CS, ward score), dead/respawn state; timestamped
  events (kills, objectives, turrets); game time.
- Does NOT provide: map positions, wards, vision, other players' gold. No advice may depend on them.
- Poll every 1 s (configurable). Handle game end and API disappearance without crashing.

### 5.2 League Client API (LCU), unofficial
- Port and password come from the `lockfile` in the game install folder (mounted read-only in Docker).
  Riot does not officially support it for third parties: isolate it in one adapter and degrade gracefully.
- Allowed uses: client phase (`/lol-gameflow/v1/gameflow-phase`), champion select session
  (`/lol-champ-select/v1/session`: picks, bans, assigned position) and end-of-game stats as a fallback.
- Forbidden: using hidden player identities from champion select to look anyone up.

### 5.3 Riot API (history)
- Implement the full platform → regional routing table from Riot's docs (e.g. `br1`/`na1`/`la1`/`la2`
  → `americas`; `euw1`/`eun1`/`tr1`/`ru` → `europe`; `kr`/`jp1` → `asia`; SEA platforms → `sea`).
  Verify the current table before coding.
- Flow: Riot ID → PUUID (account-v1) → match IDs → match → timeline.
- The timeline has per-minute frames (gold, CS, XP, position per player) and positioned events (kills,
  wards, items, objectives). It powers the post-game review.
- Each user brings their own key. Development keys expire every 24 h; personal keys do not and are meant
  for individual projects. Limits for both: 20 requests/s and 100 per 2 min. Implement a rate-limited
  queue that honors rate-limit headers and `Retry-After`.
- On 401/403, show a clear banner with how to renew the key.
- A finished match can take minutes to appear: retry with backoff.

### 5.4 Data Dragon (static, official)
- Versions: `https://ddragon.leagueoflegends.com/api/versions.json`.
- Data per locale: `.../cdn/{version}/data/{locale}/item.json`, `champion.json`, `runesReforged.json`.
- Item and champion icons come from here. Cache per version in the data directory.

### 5.5 Benchmarks
- Format: versioned JSON per patch and rank tier, keyed by champion and role, with metric values at
  minute marks (CS, K+A, deaths, KP, wards placed, roaming K+A) and win rate by game length.
- Sources, in order of preference:
  1. **Bundled community dataset** in `data/benchmarks/`, produced by the builder below.
  2. **Benchmark builder** (`wardlight benchmarks build --tier EMERALD --patch 26.23 --matches 2000`):
     samples ranked matches through the Riot API with the user's key, respecting rate limits, and
     writes aggregate stats (approved use: aggregate stats that do not target specific players).
  3. **Personal baseline**: rolling average of the player's own last N games per champion.
- Never scrape statistics websites.

### 5.6 Recording and replay
- From milestone M1: a command records a real match (Live Client snapshots every second, events,
  champion select session) into a `.jsonl.gz` file.
- Replay mode plays a recording at 1×, 10× or instantly. This is how the app is developed and tested
  without the game. Recordings used as fixtures are anonymized (replace other players' names and IDs).

## 6. Game lifecycle

| Phase | What Wardlight does | LLM |
|---|---|---|
| Lobby / queue | Shows today's session (games, W/L, limits) and the current focus points | No |
| Champion select | Once the player's champion and lane opponent are known, builds the **game plan** | Yes (pre-game) |
| Loading | Completes the plan with all 10 champions from the Live Client | Only if something changed |
| In game | Updates numbers every second; refreshes the live read on relevant events | Yes (live), capped |
| End of game | Fetches match + timeline, computes metrics, writes the review, updates the profile | Yes (post-game) |
| Weekly | Weekly review: trends and new goals | Yes (weekly review) |

## 7. User interface

Visual details in `docs/DESIGN.md` and the reference `docs/design/mockup.html`.

### 7.1 Game (main tab)
Cards, all visible at once on a 1920×1080 window; reflows to two columns and then one column on
smaller windows (live card always first):
1. **Match header:** player's champion vs lane opponent, both teams, game time, current phase
   (laning / mid game / late game) and the team-comp win condition.
2. **Live now:** one-line situation, 2–3 options with reason and "applies when", build adjustment as
   options, "updated N s ago". Subtle highlight on change. Never imperative.
3. **Build:** core path with icons plus situational branches; the branch the live read favors is highlighted.
4. **Matchup:** 3–5 tips for the lane matchup.
5. **Focus:** the player's 3 current focus points, each with the number behind it.
6. **Plan by phase:** 0–14, 14–25, 25+ min; current phase highlighted by the game clock.
7. **Your pace:** player's own CS (and projection at 10 min), ward score, deaths and KP against targets.
8. **Today's session** (header chip): games, W/L, current streak and the limits the player set.

### 7.2 Post-game
- Summary of the last match: 3 lessons, each backed by data.
- Death timeline: minute, place (from the timeline map), alone or with allies, what the team lost next.
- Metrics vs. the champion benchmark: CS at 10/15, gold and CS diff vs. lane opponent, KP at 10/15/20,
  roaming K+A, wards placed before 10 min, control wards, vision per minute, damage share, deaths after 25 min.
- Match history with filters (champion, role, result, weekday).

### 7.3 Progress
- Weekly trends of key metrics, per champion and role.
- Champion pool: games, win rate and metrics per champion and role.
- Session patterns: win rate by weekday, hour, position in the session and after consecutive losses.
- LLM weekly review and current goals (editable).

### 7.4 Models & Costs
- **Model per feature:** pre-game, live, post-game, weekly review. Choices: any installed local model,
  Claude Haiku 5.5, Sonnet 5.5, Opus 5.5. Show estimated cost per game and measured latency next to each.
- **Local models:** list installed models (name, size, quantization, loaded or not), recommended models
  for the detected or declared hardware, **install with progress bar**, delete, and a quick benchmark
  (tokens/s and time to first token) on a recorded game.
- **Spend:** today, 7 days, 30 days, current month, month-end projection; by feature, model and game.
  Daily spend chart stacked by feature.
- **Simulator:** "if I used model X for everything", computed from the real recorded token counts.
- **Monthly budget** with progress bar, warning at 80%, hard stop at 100% (falls back to local and says so).
- **Recent calls:** time, feature, model, tokens, cost, latency, prompt version.
- Currency: USD plus an optional second currency with a configurable exchange rate.

### 7.5 Settings
Riot accounts (Riot ID + platform), API keys (Riot, Anthropic) with status, connectivity endpoints,
poll interval, session limits, goals, language, theme, compact mode, currency, export and delete data.

### 7.6 First-run setup wizard
1. Language and Riot account (Riot ID + platform). 2. Riot API key (with link and explanation of key types).
3. Connectivity check (runs the doctor). 4. AI setup: local (pick and install a model, with hardware
hints), Claude (paste key), or both; per-feature defaults. 5. Session limits and goals. 6. Import the last
20 matches to build the first profile.

### 7.7 System status (doctor)
A page and a CLI command (`wardlight doctor`) that checks: Live Client reachable (when a game is
running), LCU lockfile found and API reachable, Riot API key valid, Data Dragon reachable, Ollama
reachable and models present, Anthropic key valid, disk space. Every failure comes with a concrete fix.

## 8. LLM

### 8.1 Providers and routing
`LLMRouter.run(feature, context) -> ValidatedResult` picks the provider from the feature setting, builds
the prompt, calls the model, validates, records cost and applies fallback. Providers:
- `OllamaProvider` (`/api/chat` with JSON-schema structured output; `/api/tags`, `/api/pull`,
  `/api/delete`, `/api/ps` for model management).
- `AnthropicProvider` (official SDK; prompt caching for the stable part of the context).
- `OpenAICompatibleProvider` for other local servers (LM Studio, llama.cpp server) by base URL.

Suggested defaults (user can change everything):

| Feature | Default | Alternative | Note |
|---|---|---|---|
| Pre-game | Haiku 5.5 | local / Sonnet 5.5 | One call per game |
| Live | Haiku 5.5 | local | Many short calls: must be cheap and fast |
| Post-game | Sonnet 5.5 | Haiku 5.5 / local | Quality matters most here; latency does not |
| Weekly review | Sonnet 5.5 | Opus 5.5 | Once a week; the only place Opus makes sense |

If no Claude key is configured, every feature defaults to the local model.
Model IDs: `claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5` (confirm in Anthropic's docs).

### 8.2 Local model setup
- Ollama ships as a Compose service with a persistent models volume; an init step pulls the configured
  default model on first start. GPU is opt-in through a Compose override (see `docs/DEPLOYMENT.md`).
- Recommended models live in `config/local-models.yaml` as tiers by memory (CPU-only, ~8 GB, ~12–16 GB,
  ~24 GB VRAM). Verify every tag exists on the Ollama library before adding it; evaluate at least two
  candidates per tier against recorded games and Claude output, and record the result in an ADR.
- Detect hardware when possible (Ollama's `/api/ps` and logs, `nvidia-smi` when available); otherwise
  ask the user in the wizard.
- Local inference shares the GPU with the game: measure the FPS impact and offer "don't use the local
  model during a match" (falls back to deterministic content or Claude).

### 8.3 Prompts
- One file per feature in `src/wardlight/prompts/`, versioned; the version is stored with every call.
- Context assembled by code: compact profile (1–2k tokens), champion data from Data Dragon, the list of
  allowed items (IDs and localized names), game state summarized as numbers.
- Output: fixed JSON schema per feature. Live example:
  `{situation, options:[{title, why, applies_when}], build:{options:[item_id], why}, watch_out:[...]}`.
- Validation: Pydantic + IDs within the allowed list + policy guardrail (see `docs/RIOT_POLICY.md`).
  On failure retry once; on a second failure show only deterministic data.
- Models do not know the current patch: never trust model knowledge about items or numbers.

### 8.4 Live read refresh policy
- Player numbers: every second, no LLM.
- New LLM read only on triggers: a kill or death involving the player or their lane opponent, an
  objective taken, a legendary item completed by anyone, a phase change (14 and 25 min), or 60 s without
  a trigger.
- Minimum 45 s between reads, cap per game (default 25), cancel when the game ends.

## 9. Costs

### 9.1 Price table
USD per million tokens, from Anthropic's official pricing page on 2026-11-28. Stored in the database with
an effective date and editable in the UI.

| Model | Input | Output | Cache read | Cache write (5 min) |
|---|---|---|---|---|
| Haiku 5.5 (prompt ≤ 100k tokens) | 0.10 | 0.50 | 0.01 | 0.125 |
| Haiku 5.5 (prompt > 100k tokens) | 0.50 | 2.50 | 0.05 | 0.625 |
| Sonnet 5.5 | 2.00 | 10.00 | 0.10 | 2.50 |
| Opus 5.5 | 4.00 | 20.00 | 0.20 | 5.00 |
| Local | 0 | 0 | — | — |

For Haiku the tier depends on the total prompt size of that call (cache included).

### 9.2 Tracking
Table `llm_calls`: id, timestamp, feature, provider, model, prompt version, input/output/cache tokens,
cost in USD, latency, success/error, match id. Cost comes from the `usage` the API returns, never from
estimating text length.

### 9.3 Estimates
- Average cost per game per feature (last 20 games) × games per day (last 14 days) → month projection.
- Simulator applies another model's prices to the real recorded tokens.
- Starting reference (before data exists): pre-game + post-game + ~25 live reads per game cost about
  US$ 0.02 per game with Haiku everywhere; switching only post-game to Sonnet brings it to about US$ 0.09.

## 10. Analytics (domain layer)

Pure functions, tested on recorded timelines:
- CS and gold at 10 and 15 min; diff vs. lane opponent.
- Cumulative KP per minute; roaming K+A (by position in the timeline).
- Deaths: minute, position, alone or not (no ally within a radius), under tower, what the team lost next.
- Wards placed before 10 min, control wards bought, vision per minute.
- Item completion times; minutes without CS late in the game.
- Session: position of the game in the day, streaks, weekday and hour.
- Recurring patterns over the last N games → focus-point candidates (rule-based with configurable
  thresholds; the LLM only writes the text).

## 11. Persistence

SQLite with Alembic migrations. Minimum tables: `accounts`, `settings`, `pricing`, `matches`,
`match_metrics`, `deaths`, `pregame_plans`, `live_reads`, `postgame_reports`, `profile_versions`,
`sessions`, `llm_calls`, `recordings`. Raw Riot responses as compressed files in the data directory.

## 12. Configuration and secrets

- 12-factor style: environment variables (with `.env` for Docker Compose), validated by
  `pydantic-settings`; `.env.example` documents every variable with safe defaults.
- Secrets can come from env vars, Docker secrets or the setup wizard. Wizard-entered secrets are stored
  in a separate file in the data volume with `0600` permissions, never returned by the API (masked),
  never logged, never sent to an LLM.
- The server binds to `127.0.0.1` on the host by default. Optional LAN access (e.g. to view on a tablet)
  is off by default and requires an access token.

## 13. Engineering practices

- Layered code: adapters (I/O) → domain (pure) → services (orchestration) → API → UI.
- Typed everywhere (mypy strict on domain/services; TypeScript strict).
- Unit tests for all of `domain/`; adapter tests with respx; end-to-end replay test of a recorded game in CI.
- Structured logs with rotation in the data dir; never log secrets.
- Failures (network, game API gone, LLM down) never crash the app: each card shows what it has.
- Accessibility: keyboard navigation, AA contrast, no color-only signals.
- Dependencies: few and mature, ranges in manifests, exact versions in lockfiles, automated update PRs.
  Verified list in `docs/DEPENDENCIES.md`.

## 14. Repository and GitHub workflow

- Public repository. Conventional Commits, one branch per issue, PRs with description and checklist,
  CI green before squash-merge, protected `main`.
- Milestones and issues on GitHub mirror section 15. Labels: `type:*`, `area:*`, `priority:*`.
- Automated releases from Conventional Commits (changelog + semver tags); Docker image published to
  GitHub Container Registry on release.
- Community files: README, LICENSE, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, issue and PR templates.
- Riot's legal boilerplate visible in the README and in the app footer (exact text from Riot's policies page).

## 15. Milestones

| Milestone | Delivers | Done when |
|---|---|---|
| M0 Foundation | Repo, structure, tooling, CI, pre-commit, community files, Dockerfile + Compose (app + Ollama), `.env.example`, empty UI shell | `docker compose up` serves the shell; CI green |
| M1 Data | Adapters (Live Client, LCU, Riot API, Data Dragon), `game_watcher`, recorder and replay, `doctor` | A real game is recorded and plays back in replay mode, inside Docker |
| M2 Post-game | Metrics, benchmarks format + personal baseline, Post-game tab (no LLM yet) | Metrics match hand-checked values on a recorded fixture |
| M3 LLM & costs | `LLMRouter`, three providers, cost tracking, Models & Costs tab, local model install UI, post-game review with LLM | Switching models in the UI changes the provider; costs add up correctly; a model installs from the UI |
| M4 Pre-game | Champion select, game plan, Game tab static sections, setup wizard | Plan shows before loading ends; a new user can set up without editing files |
| M5 Live | Live card, pace, phase by clock, guardrails | Full replay without guardrail violations; per-game cap respected |
| M6 Progress | Profile, session patterns, weekly review, goals, benchmark builder | Profile updates by itself after each game |
| M7 Polish | Responsive layouts, compact mode, PWA install, i18n (en + one more), release automation | A non-developer installs and uses it for a week from the README |

Post-game comes before live on purpose: it holds the most value and carries no policy risk.

## 16. Out of scope

In-game overlay, voice, importing runes or items into the client, any automated action, data about other
players beyond what the match shows, hosted multi-user service.

## 17. Questions for the maintainer before starting

1. License (MIT or Apache-2.0 suggested) and final project name.
2. Hardware for local models (GPU and VRAM) and Docker setup (Docker Desktop or Docker Engine in WSL).
3. Riot API key type available (development or personal) and whether a Claude Console key exists.
4. Default monthly LLM budget and secondary currency.
5. Default session limits (suggestion: at most 4 games per day, stop after 2 losses in a row).
