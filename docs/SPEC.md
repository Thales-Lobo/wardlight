# Wardlight — Product Specification

Version 2 · 2026-11-29 · written against League of Legends patch 26.23 (Data Dragon 16.23.1).
Living document: when a decision changes, update this file and record why in `docs/adr/`.
How it is built: [`ARCHITECTURE.md`](ARCHITECTURE.md). How it is tested: [`TESTING.md`](TESTING.md).
Status and next steps: [`PLAN.md`](PLAN.md).

## 1. Goal

Wardlight is a self-hosted, open-source AI coach for League of Legends. Any player can run it on their
own machine to get:

1. a **game plan before each match** (matchup, build with situational branches, rune page, summoner
   spells and skill order, personal focus points);
2. a **live read during the match** that adapts to the game, always phrased as options with reasons;
3. an **automatic post-game review** that compares the match with benchmarks and updates the player profile;
4. **progress tracking** over weeks (trends, champion pool, session habits);
5. **model choice per feature** (local model or Claude) with full **cost tracking and budgets**.

Once configured, the player opens Wardlight and plays. Nothing is copied or pasted by hand, and
**nobody ever needs a terminal**.

## 2. Users, scope and distribution

- Any League of Legends player, any role, any region. Nothing in the code or docs is tied to a specific
  account. Players can register several Riot accounts and switch the active one.
- Runs on the player's machine. **Primary distribution: a native desktop app**, Windows first, macOS
  later from the same code (ADR 0002). Docker Compose stays for development, CI end-to-end tests and
  advanced self-hosting; native `uv run` for development ([`DEPLOYMENT.md`](DEPLOYMENT.md)).
- The UI is a web app (React) shown in the desktop window, or in a browser in Docker mode (installable
  as a PWA). It works in any window size: a second monitor, a corner of the main screen, or minimized
  and checked between games. No in-game overlay.
- Every feature is reachable from the UI: the doctor is the System page; recording, replay and evals
  live under Settings > Developer. The CLI exists for development and CI only.
- English UI by default, built with i18n from day one (strings in locale files). LLM output language is
  a user setting.

### 2.1 Desktop app behavior

- Per-user installer (NSIS, no admin rights), Start menu entry, uninstaller that keeps user data unless
  the user ticks "delete app data". Unsigned at first (README documents the SmartScreen warning).
- Single instance; closing the window hides it to the tray; tray icon shows the state (idle,
  champion select, in game) with Open, Pause, Open logs folder and Quit. Window size and position are
  remembered.
- Optional "start with Windows" and "show the window when champion select starts" (both off by default).
  Notifications are off by default and never play a sound.
- Auto-update through signed update manifests on GitHub Releases; the user confirms before installing.
- The backend runs as a bundled sidecar bound to a random port on `127.0.0.1` and accepts only
  requests carrying a per-launch token that only the app's webview receives.
- Running natively on Windows, the app reaches the Live Client, the LCU and Ollama for Windows directly.

## 3. Coaching principles (they drive every feature)

1. **Options, not orders.** In-game advice shows 2–3 alternatives with the reason and when each applies.
   The player decides. This is also a Riot policy requirement ([`RIOT_POLICY.md`](RIOT_POLICY.md)).
2. **Few points at a time.** At most 3 focus points per game.
3. **Data before opinion.** Every tip points to a real number or event
   ("KP at 10 min: 20%; LeBlanc Emerald average: 35%").
4. **Compare against the right baseline.** Benchmarks are per champion, role and rank tier. A generic
   "mid laner" target is never used when a champion-specific one exists.
5. **Readable at a glance.** The player looks for 1–2 seconds. Strong visual hierarchy.
6. **Outside the game matters too.** Long sessions and losing streaks are tracked; the app reminds the
   player of the limits they chose.

## 4. Architecture (summary)

```text
 League Client (LCU)  ─► game watcher ─► phase (idle, champ select, loading, in game, post-game)
 Live Client :2999    ─► live engine  ─► live state + events ─► event bus ─► SSE ─► UI (Game tab)
 Riot API (match-v5)  ─► post-game    ─► metrics (domain) ─► report ─► player profile
 Data Dragon          ─► catalog of items, champions, runes (per version, cached)
                              │
                         LLMRouter ─► Ollama | Anthropic | OpenAI-compatible
                              │
                         llm_calls (costs) ─► Models & Costs tab
```

Hexagonal backend (domain, application with ports, adapters), one composition root, typed in-process
event bus, thin Tauri shell. Details, schema and data formats: [`ARCHITECTURE.md`](ARCHITECTURE.md).
All host-specific addresses (Live Client URL, LCU lockfile path, Ollama URL) are configuration with
presets per runtime mode. The data directory is never inside the repository.

## 5. Data sources

### 5.1 Live Client Data API (in game, official, local)

- `https://127.0.0.1:2999` (Docker Desktop: `https://host.docker.internal:2999`; Docker in WSL with
  mirrored networking + host network: `https://127.0.0.1:2999`). Configurable.
- Only exists while a match is running. The certificate is signed by Riot's root certificate
  (`certs/riotgames.pem`, official link in Riot's Game Client API docs). Keep chain verification; relax
  only the host-name check when the host is not `127.0.0.1`.
- The game serves its own spec at `/swagger/v3/openapi.json` (and `/swagger/v2/swagger.json`); contract
  tests validate our models against a captured copy.
- Endpoints (all `GET /liveclientdata/…`): `allgamedata`, `activeplayer`, `activeplayername`,
  `activeplayerabilities`, `activeplayerrunes`, `playerlist`, `playerscores`, `playersummonerspells`,
  `playermainrunes`, `playeritems`, `eventdata`, `gamestats`. Wardlight polls `allgamedata` (includes
  events).
- Provides: the player's stats, gold, level, abilities and runes; for every player: champion, team,
  position, items, scoreboard (kills, deaths, assists, CS, ward score), dead/respawn state; timestamped
  events (kills, objectives, turrets); game time.
- Does NOT provide: map positions, wards, vision, other players' gold. No advice may depend on them.
- Poll every 1 s (configurable). Game end and API disappearance never crash anything.
- Implemented (#13): one `GET /liveclientdata/allgamedata` per poll (`WARDLIGHT_LIVE_CLIENT_URL`,
  `WARDLIGHT_POLL_INTERVAL_S`), only while the client's phase allows a game (not at home, in a lobby
  or in champion select). It is mapped to a snapshot in which players are slots (1, 2, 3… in the
  game's order): every name, including those inside events, is matched to a slot at the edge and
  dropped, and a bare game name shared by two players is not guessed. Read: game time, mode and map;
  per player the team, champion, position, level, items, scores, summoner spells, keystone and rune
  trees, and the dead state with the respawn time the scoreboard shows; for the player, gold, level,
  ability levels and runes; events with their slots, the dragon type, turret or inhibitor, stolen
  flag, kill streak, acing team and result. No answer, a loading game (`404`) and a closed game read
  as "no game"; a few missed polls in game are tolerated, and the game's `GameEnd` event moves the
  lifecycle to post-game.

### 5.2 League Client API (LCU), unofficial

- Port and password come from the `lockfile` in the game install folder (format
  `name:pid:port:password:protocol`; it exists only while the client runs). In Docker the folder is
  mounted read-only. Riot states the LCU "is not officially supported for use with third party
  applications": it is isolated in one adapter and everything degrades gracefully without it.
- TLS: the certificate (CN `rclient`) chains to `riotgames.pem` (verified 2026-11-29); verify the chain,
  relax the host-name check. It has no Authority Key Identifier, so X.509 strict mode must be off
  (checked against a running client on 2026-12-06).
- Allowed uses: client phase (`/lol-gameflow/v1/gameflow-phase`), champion select session
  (`/lol-champ-select/v1/session`: picks, bans, assigned position) and end-of-game stats as a fallback.
- Forbidden: using hidden player identities from champion select to look anyone up. The adapter drops
  identity fields of other players before anything else sees the payload.
- Implemented (#14): the lockfile is read on every poll (`WARDLIGHT_LCU_LOCKFILE`, default in the
  install folder; host `WARDLIGHT_LCU_HOST`, default `127.0.0.1`). The session is read through an
  allow-list of fields: game id, stage (timer phase), local cell, bans, and per ally the cell,
  champion, declared intent, assigned position and summoner spells; per enemy only the cell and the
  locked champion. No identity field is read for anyone.

### 5.3 Riot API (history)

- Platform routing values (from Riot's docs, 2026-11-29): `BR1`, `EUN1`, `EUW1`, `JP1`, `KR`, `LA1`,
  `LA2`, `NA1`, `OC1`, `TR1`, `RU`, `PH2`, `SG2`, `TH2`, `TW2`, `VN2`. Regional values: `AMERICAS`, `ASIA`,
  `EUROPE`, `SEA`.
- match-v5 routing: `AMERICAS` ← NA1, BR1, LA1, LA2 · `ASIA` ← KR, JP1 · `EUROPE` ← EUN1, EUW1, TR1, RU
  · `SEA` ← OC1, PH2, SG2, TH2, TW2, VN2. account-v1 accepts `AMERICAS`, `ASIA`, `EUROPE` (any cluster
  can look up any account; SEA platforms use `ASIA`). Re-check the table when Riot adds platforms.
- Flow: Riot ID → PUUID (account-v1) → match IDs → match → timeline.
- The timeline has per-minute frames (gold, CS, XP, position per player) and positioned events (kills,
  wards, items, objectives). It powers the post-game review.
- Each user brings their own key. Development keys expire every 24 h; personal keys do not and are for
  "products intended for just the developer or a small private community". Personal key limits: 20
  requests/s and 100 per 2 min, per region. Rate-limited queue honors rate-limit headers and `Retry-After`.
- On 401/403: a clear "renew your key" message on the System page and a banner in the UI, each with a
  field to paste the new key (stored in the secret store).
- A finished match can take minutes to appear: retry with backoff.
- Implemented (#12): `adapters/outbound/riot_api/` (account by Riot ID, match ids by PUUID, match,
  timeline, and lol-status-v4 platform data as a cheap key check). Matches and timelines are kept raw
  for the importer (ADR 0007), checked only for their match id. `application/riot.py` `RiotGateway`
  records the key's state (`missing`, `unchecked`, `valid`, `rejected`) per key value, checks it at
  startup and on demand (`GET /api/riot/key`, `POST /api/riot/key/check`), and the System page card
  and the banner show it; a key pasted there is checked at once.

### 5.4 Data Dragon (static, official)

- Versions: `https://ddragon.leagueoflegends.com/api/versions.json` (latest 16.23.1 = in-game 26.23).
- Data per locale: `.../cdn/{version}/data/{locale}/item.json`, `champion.json` (and
  `champion/{id}.json` for ability names and icons), `runesReforged.json` (trees, keystones, runes),
  `summoner.json` (summoner spells).
- Item and champion icons come from here. Cache per version in the data directory.

### 5.5 Benchmarks

- Format: versioned JSON per patch and rank tier, keyed by champion and role, with metric values at
  minute marks, win rate by game length and **loadouts**: rune pages (keystone, primary and secondary
  trees, runes, stat shards), summoner spell pairs and skill orders, each with games, pick rate and win
  rate ([`ARCHITECTURE.md`](ARCHITECTURE.md#13-benchmarks-format-v1)). Loadouts come from match-v5
  participants (`perks`, `summoner1Id`, `summoner2Id`) and timeline `SKILL_LEVEL_UP` events.
- Sources, in order of preference:
  1. **Bundled community dataset** in `data/benchmarks/`, produced by the builder below.
  2. **Benchmark builder** (Settings > Developer, or `wardlight benchmarks build --tier EMERALD
     --patch 16.23 --matches 2000`): samples ranked matches through the Riot API with the user's key,
     respecting rate limits, and writes aggregate stats that do not target specific players.
  3. **Personal baseline**: rolling average of the player's own last N games per champion and role,
     including the loadouts the player used and how they went.
- Never scrape statistics websites.

### 5.6 Recording and replay

- From M1: record a real match (Live Client snapshots every second, events, champion select session)
  into a `.jsonl.gz` file, from Settings > Developer or `wardlight record`.
- Replay plays a recording at 1×, 10× or instantly through the same ports as a real game. This is how
  the app is developed and tested without the game. Fixtures are anonymized.
  Format: [`ARCHITECTURE.md`](ARCHITECTURE.md#12-recording-format-v1).
- Implemented (#16): Settings > Developer (collapsed) has "Record games" (one file per game, from
  champion select to the end of post-game, in the data folder's `recordings/`), the recordings with
  Replay (1×, 10×, instant), Anonymize and Delete, and the running replay with Stop. Development:
  `wardlight record`, `wardlight replay FILE --speed 10x`, `wardlight anonymize IN OUT`;
  `WARDLIGHT_RECORD_GAMES`, `WARDLIGHT_REPLAY_FILE` and `WARDLIGHT_REPLAY_SPEED` do the same in
  Docker. Local recordings keep in-game player names; anonymize before sharing one.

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

Visual details in [`DESIGN.md`](DESIGN.md) and the reference `docs/design/mockup.html`.

### 7.1 Game (main tab)

Cards, all visible at once on a 1920×1080 window; reflows to two columns and then one column on
smaller windows (live card always first):

1. **Match header:** player's champion vs lane opponent, both teams, game time, current phase
   (laning / mid game / late game) and the team-comp win condition.
2. **Live now:** one-line situation, 2–3 options with reason and "applies when", build adjustment as
   options, "updated N s ago". Subtle highlight on change. Never imperative.
3. **Build:** core path with icons plus situational branches; the branch the live read favors is highlighted.
4. **Loadout:** rune page (keystone, primary and secondary trees, stat shards), summoner spells and
   skill order (max order and first levels), with Data Dragon names and icons, pick and win rate, a
   one-line reason, and situational alternatives (e.g. vs heavy AD, vs a lane bully). Candidates come
   from the benchmarks and the player's history; the LLM only chooses among their IDs and explains.
   Display only: nothing is imported into the client ([`RIOT_POLICY.md`](RIOT_POLICY.md)).
5. **Matchup:** 3–5 tips for the lane matchup.
6. **Focus:** the player's 3 current focus points, each with the number behind it.
7. **Plan by phase:** 0–14, 14–25, 25+ min; current phase highlighted by the game clock.
8. **Your pace:** player's own CS (and projection at 10 min), ward score, deaths and KP against targets.
9. **Today's session** (header chip): games, W/L, current streak and the limits the player set.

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
- **Monthly budget** (default US$ 10) with progress bar, warning at 80%, hard stop at 100% (falls back
  to local and says so).
- **Recent calls:** time, feature, model, tokens, cost, latency, prompt version.
- Currency: USD plus an optional second currency (none by default) with a configurable exchange rate.

### 7.5 Settings

Riot accounts (Riot ID + platform), API keys (Riot, Anthropic) with status and a paste field,
connectivity endpoints, poll interval, session limits (default: at most 4 games a day, stop after 2
losses in a row, shown as reminders), goals, language, theme, compact mode, currency, desktop options
(start with Windows, show on champion select, notifications), export and delete data.
**Developer** section: record a match, replay a recording (1×/10×/instant), anonymize a recording, run
evals, build benchmarks, open the data folder.

### 7.6 First-run setup wizard

1. Language and Riot account (Riot ID + platform). 2. Riot API key (with link and explanation of key
types). 3. Connectivity: detects the League install (default paths and
`C:\ProgramData\Riot Games\RiotClientInstalls.json`), the LCU, the Live Client (when a game runs) and
Ollama; runs the doctor. 4. AI setup: local (if Ollama is missing, explain and, with consent, open the
official installer or run winget; pick and pull a model with hardware hints and a progress bar),
Claude only (paste key), or both; per-feature defaults. 5. Session limits and goals. 6. Import the last
20 matches to build the first profile.

### 7.7 System page (doctor)

Checks: Live Client reachable (when a game is running), LCU lockfile found and API reachable, Riot API
key valid, Data Dragon reachable, Ollama reachable and models present, Anthropic key valid, disk space.
Every failure comes with a concrete fix. **Live probe**: with a game running, tries every route
(`127.0.0.1`, `host.docker.internal`, the Windows host IP) and reports which works. Runtime metrics
([`TESTING.md`](TESTING.md#7-runtime-metrics)). Same checks from `wardlight doctor` for development.

Implemented (#17): the System page runs the checks when it opens ("Run again" repeats them): League
client (lockfile, API), game, Riot API key, Data Dragon, Ollama (`WARDLIGHT_OLLAMA_URL`), Anthropic
key (set or not; it is validated when Claude is first used, M3) and disk space (warning below 1 GB,
failure below 200 MB). Each result is ok, info, warning or failed, with the fix. The client and game
checks use the watcher's last poll. "Probe routes" opens a TCP connection to the game's port 2999
and the client's lockfile port on `127.0.0.1`, `host.docker.internal` and the default gateway (the
Windows host from WSL in NAT mode). `wardlight doctor [--probe]` prints the same and exits 1 when a
check fails.

## 8. LLM

### 8.1 Providers and routing

`LLMRouter.run(feature, context) -> ValidatedResult` picks the provider from the feature setting, builds
the prompt, calls the model, validates, records cost and applies fallback
([`ARCHITECTURE.md`](ARCHITECTURE.md#6-llm)). Providers:

- `OllamaProvider` over plain httpx2 (`/api/chat` with JSON-schema structured output; `/api/tags`,
  `/api/pull`, `/api/delete`, `/api/ps` for model management). ADR 0005.
- `AnthropicProvider` (official SDK; structured outputs; prompt caching for the stable part of the
  context; refusal stop reason handled).
- `OpenAICompatibleProvider` for other local servers (LM Studio, llama.cpp server) by base URL.

**Local first.** Without a Claude key every feature uses the local model. Suggested defaults once a
Claude key exists (the user can change everything):

| Feature | With Claude key | Without | Note |
|---|---|---|---|
| Pre-game | Haiku 5.5 | local | One call per game |
| Live | Haiku 5.5 | local | Many short calls: must be cheap and fast |
| Post-game | Sonnet 5.5 | local | Quality matters most here; latency does not |
| Weekly review | Sonnet 5.5 | local | Once a week; Opus 5.5 is an option |

Model IDs (verified 2026-11-29): `claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5`.

### 8.2 Local model setup

- Desktop mode: Ollama for Windows installed by the user (the wizard helps); Wardlight talks to
  `http://127.0.0.1:11434`. Docker mode: Ollama ships as a Compose service with a persistent models
  volume (or an existing Ollama is used). Models are pulled from the UI with progress.
- Recommended models live in `config/local-models.yaml` as tiers by memory (CPU-only, ~8 GB, ~12–16 GB,
  ~24 GB VRAM). Verify every tag exists on the Ollama library; evaluate at least two candidates per
  tier with the eval suite (§8.5) and record the result in an ADR.
- Detect hardware when possible (Ollama's `/api/ps`, the server log, `nvidia-smi` when available);
  otherwise ask in the wizard.
- Local inference shares the GPU with the game: measure the FPS impact and offer "don't use the local
  model during a match" (falls back to deterministic content or Claude).

### 8.3 Prompts

- One file per feature in `src/wardlight/prompts/`, versioned; the version is stored with every call.
  Any prompt change bumps the version and runs the evals.
- Context assembled by code: compact profile (1–2k tokens), champion data from Data Dragon, the list of
  allowed items (IDs and localized names), game state summarized as numbers.
- Output: fixed JSON schema per feature. Live example:
  `{situation, options:[{title, why, applies_when}], build:{options:[item_id], why}, watch_out:[...]}`.
- Validation: Pydantic + IDs within the allowed list + policy guardrail + grounding check. On failure
  retry once; on a second failure show only deterministic data.
- Models do not know the current patch: never trust model knowledge about items or numbers.

### 8.4 Live read refresh policy

- Player numbers: every second, no LLM.
- New LLM read only on triggers: a kill or death involving the player or their lane opponent, an
  objective taken, a legendary item completed by anyone, a phase change (14 and 25 min), or 60 s without
  a trigger.
- Minimum 45 s between reads, cap per game (default 25), cancel when the game ends.

### 8.5 Evaluations

An offline eval suite scores every feature × provider × model × prompt version on anonymized recorded
games (JSON validity, guardrail pass rate, grounding, allow-list violations, latency, tokens, cost).
Stub model in CI, real models locally. Details: [`TESTING.md`](TESTING.md#4-llm-evaluations).

## 9. Costs

### 9.1 Price table

USD per million tokens, from Anthropic's official pricing (checked 2026-11-29). Stored in the database
with an effective date and editable in the UI.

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
- Wards placed before 10 min, control wards bought, vision per minute, damage share.
- Item completion times; minutes without CS late in the game.
- Session: position of the game in the day, streaks, weekday and hour.
- Recurring patterns over the last N games → focus-point candidates (rule-based with configurable
  thresholds; the LLM only writes the text).

## 11. Persistence

SQLite with Alembic migrations, applied at startup. Tables and columns:
[`ARCHITECTURE.md`](ARCHITECTURE.md#11-persistence). Raw Riot responses as compressed files in the data
directory.

## 12. Configuration and secrets

- 12-factor style: environment variables (with `.env` for Docker Compose), validated by
  `pydantic-settings`; `.env.example` documents every variable with safe defaults.
- Secrets: Windows Credential Manager through keyring in the desktop app; environment variables,
  Docker secrets or a `0600` secrets file in the data volume in Docker mode. Never returned by the API
  (masked), never logged, never sent to an LLM.
- The server binds to `127.0.0.1` by default. Optional LAN access (e.g. to view on a tablet) is off by
  default and requires an access token. The desktop sidecar always requires its per-launch token.

## 13. Engineering practices

Layered code with enforced boundaries, typed everywhere, tests at every level, structured logs with
rotation in the data dir, failures that never crash the app, accessibility (keyboard navigation, AA
contrast, no color-only signals), few mature dependencies. See [`ARCHITECTURE.md`](ARCHITECTURE.md),
[`TESTING.md`](TESTING.md) and [`DEPENDENCIES.md`](DEPENDENCIES.md).

## 14. Repository and GitHub workflow

- Public repository. Conventional Commits, one branch per issue, PRs with summary, test notes and
  checklist, CI green before squash-merge, protected `main` (required `CI / ok` check).
- Milestones and issues on GitHub mirror section 15. Labels: `type:*`, `area:*`, `priority:*`,
  `needs:maintainer`.
- Automated releases from Conventional Commits (release-please: changelog + semver tag); on release the
  Docker image goes to GitHub Container Registry (amd64 + arm64) and the Windows installer plus the
  signed updater manifest are attached to the GitHub Release.
- Personal project, public and open source: no outside contributors or community. Pull requests and
  issues are limited to collaborators; forks are welcome. Repository files: README, LICENSE
  (Apache-2.0), a short CONTRIBUTING, SECURITY (private vulnerability reporting), and issue and PR
  templates used as the maintainer's planning tools. Riot's legal boilerplate in the README and in the app footer.

## 15. Milestones

| Milestone | Delivers | Done when |
|---|---|---|
| M0 Foundation | Repo hygiene and secret scanning, docs, backend and frontend skeletons with enforced layers, tooling, CI (backend, frontend, docs, Docker), dependency policy, release automation, repository files, Dockerfile + Compose, `.env.example`, empty UI shell | `docker compose up` serves the shell; CI green |
| M1 Data | **Desktop walking skeleton** (Tauri shell, sidecar, installer, tray, CI Windows build + smoke test), storage, secret store, adapters (Live Client, LCU, Riot API, Data Dragon), event bus + game watcher, recorder and replay, doctor + System page, host setup | A real game is recorded and plays back in replay mode, in Docker and in the desktop build |
| M2 Post-game | Match import (incl. runes, spells, skill order), metrics, benchmarks format with loadouts + personal baseline, Post-game tab (no LLM yet) | Metrics match hand-checked values on a recorded fixture |
| M3 LLM & costs | `LLMRouter`, three providers, cost tracking, Models & Costs tab, local model install UI, eval suite, post-game review with LLM | Switching models in the UI changes the provider; costs add up correctly; a model installs from the UI |
| M4 Pre-game | Champion select, game plan (incl. loadout: runes, spells, skill order), Game tab static sections, setup wizard (incl. Ollama detection/install) | Plan shows before loading ends; a new user can set up without editing files |
| M5 Live | Live card, pace, phase by clock, guardrails | Full replay without guardrail violations; per-game cap respected |
| M6 Progress | Profile, session patterns, weekly review, goals, benchmark builder (incl. loadout aggregates) | Profile updates by itself after each game |
| M7 Polish | Responsive layouts, compact mode, PWA, i18n (en + one more), auto-update flow, release polish | A non-developer installs and uses it for a week from the README |

Post-game comes before live on purpose: it holds the most value and carries no policy risk.

## 16. Out of scope

In-game overlay, voice, importing runes or items into the client, any automated action, data about other
players beyond what the match shows, hosted multi-user service, paid code signing.

## 17. Decisions and open questions

Answered at kickoff (2026-11-29): license Apache-2.0; name Wardlight; local LLM first (Claude provider
built and tested with mocks until a key exists); monthly budget US$ 10; no secondary currency by
default; session limits 4 games/day and stop after 2 losses in a row, as reminders;
release-please, plain HTTP client for Ollama, multi-arch images; desktop-first distribution (ADR 0002).

Open (tracked in [`PLAN.md`](PLAN.md)):

- Riot product registration for public distribution: Riot's general policies say "All products must be
  registered in, and audited by Riot Games through the Developer Portal", and personal keys are for
  "just the developer or a small private community". Before a public release (M7) the maintainer
  decides how to register Wardlight (see [`RIOT_POLICY.md`](RIOT_POLICY.md#distribution-and-api-keys)).
- Free code signing (e.g. SignPath Foundation): to be evaluated; the maintainer approves before applying.
