# Wardlight

Self-hosted, open-source AI coach for League of Legends. It shows a pre-game plan, a live read of the
match (always as options, never orders) and an automatic post-game review, using only official Riot data
and an LLM chosen per feature (local via Ollama, or Claude) with full cost tracking. Generic: any player,
any role, any region. Runs in Docker by default.

## Read before changing things
These files are intentionally NOT imported here (context budget). Read what the task needs:
- `docs/SPEC.md`: product, architecture, data sources, LLM and costs, milestones and acceptance criteria.
- `docs/RIOT_POLICY.md`: what the app may and may not do. Read before ANY feature that runs during a match.
- `docs/DEPLOYMENT.md`: Docker Compose, runtime modes, reaching the game from containers, GPU.
- `docs/DEPENDENCIES.md`: verified library versions and compatibility notes.
- `docs/DESIGN.md` and `docs/design/mockup.html`: design system, layouts, visual reference.
- `docs/adr/`: architecture decisions already made.

## Non-negotiable rules
1. **Riot policy.** Never read or write game memory, inject anything or automate actions. Official APIs
   only: Live Client Data, Riot API, Data Dragon; the LCU only for client phase and champion select.
   No information the player would not have, no enemy cooldown or timer tracking, no unseen-enemy
   tracking, no identifying hidden players. Live advice = 2–3 options with reasons, never imperatives.
2. **Nothing personal or user-specific in the repo.** No Riot IDs, keys, recordings with real names,
   or personal data in code, docs, fixtures or commits. Fixtures are anonymized.
3. **Secrets** only in env vars, Docker secrets or the wizard's secret file in the data volume. Never in
   code, logs, fixtures, commit messages, API responses or LLM prompts. `.env.example` has no values.
4. **The LLM never invents game data.** Items, champions, runes and numbers come from Data Dragon, the
   APIs or the database. Outputs are JSON validated with Pydantic; IDs checked against allow-lists;
   deterministic fallback when validation fails.
5. **Every LLM call goes through `LLMRouter`**, which records feature, provider, model, prompt version,
   tokens (incl. cache), USD cost from the API's `usage`, latency and match id in `llm_calls`, and
   enforces the monthly budget (falls back to local and tells the user).
6. **Tests need no network and no game.** Use recordings and fixtures in `tests/fixtures/`. The app runs
   in replay mode without League of Legends installed.

## Stack
- Backend: Python 3.14, uv, FastAPI, Pydantic v2, pydantic-settings, httpx, SQLModel + Alembic (SQLite),
  sse-starlette, structlog, typer CLI.
- Frontend: React 19 + TypeScript (strict) + Vite, Tailwind, TanStack Query, zod, Recharts, i18next, PWA. pnpm.
- LLM: `LLMProvider` interface with `OllamaProvider`, `AnthropicProvider`, `OpenAICompatibleProvider`.
- Runtime: Docker Compose (`app` + `ollama`), GPU and host-network overrides. Native mode for development.
- Quality: ruff, mypy (strict in `domain/` and `services/`), pytest + respx + hypothesis, vitest,
  Playwright, eslint, prettier, pre-commit, GitHub Actions.

## Layout (target)
```
src/wardlight/
  adapters/   riot_api, live_client, lcu, ddragon, ollama, anthropic, openai_compat (I/O only)
  domain/     metrics, rules, benchmarks, guardrails (pure functions, fully tested)
  services/   game_watcher, live_engine, pregame, postgame, profile, llm_router, costs, models
  storage/    SQLModel models, Alembic migrations, repositories
  api/        FastAPI routes and SSE streams
  prompts/    one versioned prompt file per feature
  cli.py      serve, doctor, record, replay, models, benchmarks, healthcheck
web/          frontend (src/, locales/, tests/)
tests/        unit/, integration/, e2e/, fixtures/
config/       local-models.yaml and other non-secret defaults
docs/         SPEC, RIOT_POLICY, DEPLOYMENT, DEPENDENCIES, DESIGN, adr/
```

## Commands
Update this section as soon as they exist. Keep one entry point per task (poethepoet in `pyproject.toml`):
- `docker compose up -d`: run the app (+ Ollama with the `local-llm` profile) at `http://127.0.0.1:8765`.
- `uv run poe check`: ruff, mypy, pytest and the frontend checks.
- `uv run wardlight serve --replay tests/fixtures/<recording>`: run without the game.
- `uv run wardlight doctor`: connectivity and configuration checks.

## Conventions
- Everything in English: code, comments, docs, UI strings (through i18n files), commits, issues, PRs.
- Type hints everywhere. Business logic only in `domain/` and `services/`, never in routes or components.
- Metrics are pure functions tested on recorded timelines.
- Each feature that runs during a match ships with policy guardrail tests.
- UI: every card has empty, loading and error states; nothing flashes; no sounds by default; works from
  narrow windows (compact mode) to wide screens.
- Add a dependency only after checking the latest stable release; document it in `docs/DEPENDENCIES.md`.

## Git and GitHub
- Public repository. Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `perf:`,
  `build:`, `ci:`, `chore:`) with a scope when useful (`feat(live): ...`), small and atomic; each commit
  passes `uv run poe check`. Commit bodies explain the why.
- One branch per issue (`feat/…`, `fix/…`, `docs/…`), PR to `main` with summary, test notes and
  checklist, linked issue, CI green, squash merge. No direct pushes to `main` after bootstrap.
- Milestones and issues mirror `docs/SPEC.md` §15. Labels `type:*`, `area:*`, `priority:*`.
- Releases are automated from Conventional Commits (changelog + semver tag + GHCR image).
- Non-trivial decisions (libraries, data formats, approach changes) get an ADR in `docs/adr/`.

## Environment
- Developers usually work in WSL or Linux; the game runs on Windows or macOS. Reaching the game from a
  container is documented in `docs/DEPLOYMENT.md`; the doctor must explain failures with a fix.
- TLS to the game APIs: verify against Riot's root certificate; never disable verification globally.
- The app publishes its port on `127.0.0.1` only, unless the user enables LAN access with a token.

## Working with the maintainer
- Before each milestone: short plan, wait for approval. After: summary, how to run, what changed, what to
  test with a real game.
- Product or policy doubts: ask. Technical choices with an obvious best practice: decide and record.
- If something in the docs is outdated (endpoints, prices, model IDs, versions), check the official source,
  say so, and propose the fix.
- Keep this file accurate and under 150 lines.
