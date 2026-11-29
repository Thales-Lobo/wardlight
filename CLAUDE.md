# Wardlight

Self-hosted, open-source AI coach for League of Legends: a pre-game plan, a live read of the match
(always as options, never orders) and an automatic post-game review, using only official Riot data and
an LLM chosen per feature (local via Ollama, or Claude) with full cost tracking. Generic: any player,
any role, any region. Ships as a desktop app (Windows first); Docker for development and self-hosting.

## The repository is the memory

Chat history is lost between sessions; the docs are the source of truth. **Start with
`docs/PLAN.md`**, then read what the task needs (not imported here, to save context):

- `docs/PLAN.md`: status, milestone plans, maintainer requests, next steps.
- `docs/SPEC.md`: product, data sources, UI, LLM and costs, milestones and acceptance criteria.
- `docs/ARCHITECTURE.md`: layers, ports, composition root, event bus, schema, recording format.
- `docs/TESTING.md`: test pyramid, coverage gates, evals, static checks, performance budgets.
- `docs/RIOT_POLICY.md`: what the app may and may not do. Read before ANY feature that runs in a match.
- `docs/SECURITY_MODEL.md`: assets, trust boundaries, threats. Read before touching secrets, the API,
  prompts, the desktop shell, Docker or CI.
- `docs/DEPLOYMENT.md`: desktop app, Docker runtime modes, GPU, packaging.
- `docs/DEPENDENCIES.md`: verified versions and compatibility notes.
- `docs/DESIGN.md` and `docs/design/mockup.html`: design system, layouts, window and tray behavior.
- `docs/adr/`: decisions already made (and why).

One source of truth per topic: link to it instead of duplicating. This file holds rules and pointers
only; details go to `docs/`. Keep it accurate and under 150 lines.

## Non-negotiable rules

1. **Riot policy.** Never read or write game memory, inject anything or automate actions. Official APIs
   only: Live Client Data, Riot API, Data Dragon; the LCU only for client phase and champion select.
   No information the player would not have, no enemy cooldown or timer tracking, no unseen-enemy
   tracking, no identifying hidden players. Live advice = 2–3 options with reasons, never imperatives.
2. **Nothing personal or user-specific in the repo.** No Riot IDs, keys, recordings with real names,
   or personal data in code, docs, fixtures, commits or history. Fixtures are anonymized.
3. **Secrets** only in env vars, Docker secrets, Windows Credential Manager (keyring) or the app's
   secrets file in the data volume. Never in code, logs, fixtures, commits, API responses or LLM
   prompts. `.env.example` has no values. Never read `.env` or secrets files (denied in
   `.claude/settings.json`); when a key is needed, create `.env` from `.env.example` and ask the
   maintainer to fill the named variable. Never print or log keys.
4. **The LLM never invents game data.** Items, champions, runes and numbers come from Data Dragon, the
   APIs or the database. Outputs are JSON validated with Pydantic; IDs checked against allow-lists;
   grounding checked; deterministic fallback when validation fails.
5. **Every LLM call goes through `LLMRouter`**, which records feature, provider, model, prompt version,
   tokens (incl. cache), USD cost from the API's `usage`, latency and match id in `llm_calls`, and
   enforces the monthly budget (falls back to local and tells the user).
6. **Tests need no network and no game.** Recordings and fixtures in `tests/fixtures/`. The app runs in
   replay mode without League of Legends installed.
7. **Users never need a terminal.** Every feature is reachable from the UI (System page, Settings >
   Developer). The CLI is for development and CI.

## Architecture in brief (details: docs/ARCHITECTURE.md)

- Hexagonal: `domain/` pure (stdlib only) → `application/` use cases + `typing.Protocol` ports →
  `adapters/inbound` (FastAPI, SSE, CLI) and `adapters/outbound` (all I/O). `bootstrap.py` is the only
  composition root (constructor injection; no service locators, singletons or hidden state). One typed
  `Settings` object.
- Typed in-process event bus for the game lifecycle; features subscribe, never call each other.
- Adapters translate external failures into domain errors; timeouts, retries with backoff and rate
  limiting on every outbound call. No bare excepts.
- Boundaries enforced in CI: import-linter (backend), eslint-plugin-boundaries (frontend).
- Frontend: feature folders + shared UI kit; API types generated from FastAPI's OpenAPI; server state
  in TanStack Query; no business logic in components. The Tauri shell stays thin.

## Stack

- Backend: Python 3.14, uv, FastAPI, Pydantic v2, pydantic-settings, httpx2, SQLModel + Alembic (SQLite),
  sse-starlette, structlog, tenacity, keyring, typer (dev CLI). PyInstaller one-folder sidecar.
- Frontend: React 19 + TypeScript 6 (strict) + Vite, Tailwind 4, TanStack Query, openapi-fetch, zod,
  Recharts, i18next. pnpm.
- Desktop: Tauri 2 (Rust), NSIS per-user installer, signed updater manifests on GitHub Releases.
- LLM: `LlmProviderPort` with Ollama (plain httpx2), Anthropic (official SDK), OpenAI-compatible.
- Quality: ruff, mypy, import-linter, pytest + hypothesis (HTTP mocked with `httpx2.MockTransport`),
  vitest, Playwright, eslint, prettier, clippy, gitleaks, pre-commit, GitHub Actions.

## Layout

```text
src/wardlight/   domain/ application/ adapters/{inbound,outbound}/ prompts/ bootstrap.py config.py
web/             React UI: src/{app,features,shared}/, locales/, e2e/
desktop/         Tauri shell (Rust)
packaging/       PyInstaller spec and sidecar build scripts
certs/           riotgames.pem (Riot root CA) + SOURCE.md
config/          non-secret defaults (local-models.yaml)
data/benchmarks/ bundled benchmark datasets
tests/           unit/ contract/ integration/ e2e/ fixtures/
docs/            PLAN, SPEC, ARCHITECTURE, TESTING, RIOT_POLICY, DEPLOYMENT, DEPENDENCIES, DESIGN, adr/
```

## Commands

Update as soon as they exist. One entry point per task (poethepoet in `pyproject.toml`).

- `uv sync`: install the backend and dev tools (Python 3.14, locked).
- `uv run pre-commit install`: install the git hooks; `uv run pre-commit run --all-files` runs them.
- `uv run poe check`: everything CI runs for code: `check-backend` (ruff, mypy, import-linter, pytest
  with coverage gates) and `web` (eslint with boundaries, tsc, prettier, vitest, build, bundle size).
- `pnpm -C web install` once; `pnpm -C web dev` serves the UI on `http://127.0.0.1:5173` (API proxied to
  `uv run wardlight serve`); `pnpm -C web build` builds `web/dist`, which `wardlight serve` then serves.
- `uv run poe openapi`: regenerate `web/src/shared/api/schema.d.ts` after changing API routes (CI checks).
- `uv run poe fmt`: format and autofix. `uv run poe audit`: vulnerability audit (needs network).
- `uv run wardlight serve`: run the backend on `http://127.0.0.1:8765` (`--port 0 --token-stdin` is
  the desktop sidecar handshake). `uv run wardlight openapi <file>` writes the OpenAPI schema.
- `uv run python packaging/smoke_test.py uv run wardlight serve`: sidecar handshake smoke test.
- Desktop: `uv sync --group desktop && uv run poe sidecar` builds the sidecar; the Windows installer is
  built by CI (`desktop` job, artifact `wardlight-windows-installer`); steps in `docs/DEPLOYMENT.md` §1.
  `cargo fmt` works in WSL; `cargo clippy` needs the Linux prerequisites in `docs/DEPENDENCIES.md`.
- `docker compose up -d --build`: app (+ Ollama with `COMPOSE_PROFILES=local-llm`) at
  `http://127.0.0.1:8765`; on WSL with mirrored networking add `compose.hostnet.yaml` to `COMPOSE_FILE`.
- `pnpm dlx markdownlint-cli2` (add `--fix` to repair): lint all Markdown, as CI does.
- `docker run --rm -v "$PWD":/input:ro -w /input lycheeverse/lychee:0.24.2 --config lychee.toml './**/*.md'`:
  check links, as CI does.

## Definition of done (every PR)

- `uv run poe check` passes locally and CI is green.
- Docs updated in the same PR: commands, structure, env vars, behavior, schema, formats.
- Prompt changes bump the prompt version, run the evals and paste the summary in the PR.
- A new durable instruction from the maintainer is recorded in the right doc in the same PR, and the
  maintainer is told where it went.
- At the end of a milestone: update `docs/PLAN.md` (status, what changed, next steps).

## Conventions

- Everything in English: code, comments, docs, UI strings (through i18n files), commits, issues, PRs.
- Type hints everywhere; docstrings on public interfaces; small cohesive modules and short functions
  (ruff complexity limit); clear names; no dead code; no TODO without an issue link.
- Business logic only in `domain/` and `application/`, never in routes, components or the shell.
- Metrics are pure functions tested on recorded timelines. Each in-match feature ships guardrail tests.
- UI: every card has empty, loading and error states; nothing flashes; no sounds; compact to wide.
- Add a dependency only after checking the latest stable release; document it in `docs/DEPENDENCIES.md`.
- Non-trivial decisions (libraries, data formats, approach changes) get an ADR in `docs/adr/`.

## Git and GitHub

- Public repository. Conventional Commits with a scope when useful (`feat(live): ...`), small and
  atomic, bodies explain the why. Commit small and push often.
- One branch per issue (`feat/…`, `fix/…`, `docs/…`, `chore/…`), PR to `main` with summary, test notes,
  checklist and linked issue; CI green (`CI / ok`); squash merge; close the issue. Never push or
  force-push to `main`.
- Milestones and issues mirror `docs/SPEC.md` §15. Labels `type:*`, `area:*`, `priority:*`,
  `needs:maintainer`. Releases automated by release-please.

## Working with the maintainer

- Full autonomy: take the best-practice decision, record non-obvious ones as ADRs, don't wait for
  approval on plans or milestones.
- Stop only for what only the maintainer can do: restarting WSL, keys, playing a real game, installing
  a build on Windows, GitHub app installs, sudo, anything that costs money or cannot be undone. Batch
  these in `docs/PLAN.md` (Requests) and keep working on what does not depend on them.
- Ask the maintainer before any change to `.claude/settings.json` or to GitHub repository settings
  (the agent's rules deny `gh api` writes to settings; `docs/SECURITY_MODEL.md`, B10).
- Install project and user-level tools yourself; give the maintainer any sudo command. Don't touch
  anything outside the project except `.wslconfig` and Ollama models.
- Product or policy doubts: ask. If something in the docs is outdated (endpoints, prices, model IDs,
  versions, networking), check the official source, fix it and say so.
- End of each milestone: a short summary (what was done, how to run it, what to test with a real game)
  without waiting for a reply unless blocked.

## Environment

- Development in WSL or Linux; the game runs on Windows or macOS. Docker Engine in WSL needs mirrored
  networking + host network to reach the game (mode B in `docs/DEPLOYMENT.md`).
- TLS to the game APIs: verify against `certs/riotgames.pem`; relax only the host-name check where it
  cannot match; never disable verification globally.
- The backend binds `127.0.0.1` only, unless the user enables LAN access with a token.
