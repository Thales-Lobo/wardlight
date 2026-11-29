# Dependencies

Latest stable versions checked on **2026-11-29** against PyPI and the npm registry (peer dependencies
checked too). Manifests declare compatible ranges; lockfiles (`uv.lock`, `pnpm-lock.yaml`) pin exact
versions. Before adding anything, re-check the latest release, prefer what is already here, and record
non-obvious choices in an ADR. Update PRs are automated (Renovate preferred because it handles uv, pnpm,
Docker digests and GitHub Actions; confirm Dependabot support for uv before choosing it instead).

## Runtimes and tools

| Tool | Version | Notes |
|---|---|---|
| Python | 3.14 | Docker base `python:3.14-slim`. Move to newer once all wheels support it |
| uv | 0.13.10 | Package and project manager; copy the binary from the official uv image in Docker |
| Node.js | 26 LTS (26.13.x) | Build-time only (frontend) |
| pnpm | 12.23.0 | Corepack is no longer bundled since Node 25: install with `npm i -g pnpm@12` (or install corepack) and set `packageManager` in `package.json` |
| Docker + Compose v2 | current | Docker Desktop or Docker Engine |
| Ollama image | latest stable tag | `ollama/ollama`, pin the exact tag after checking Docker Hub |
| gh, git, pre-commit | current | Repo automation and hooks |

## Python: runtime

| Package | Version | Purpose |
|---|---|---|
| fastapi | 0.165.0 | HTTP API and static file serving |
| uvicorn[standard] | 0.55.0 | ASGI server |
| pydantic | 2.14.4 | Models and validation |
| pydantic-settings | 2.16.3 | Configuration from env / `.env` |
| httpx | 0.29.0 | HTTP client for Riot API, Live Client, LCU, Data Dragon, Ollama |
| sqlmodel | 0.0.50 | ORM models (on SQLAlchemy 2.1.x, currently 2.1.9) |
| alembic | 1.20.1 | Database migrations |
| aiosqlite | 0.22.1 | Async SQLite driver |
| anthropic | 2.14.0 | Official Claude SDK |
| ollama | 0.6.3 | Official Ollama client (or plain httpx; pick one in an ADR) |
| sse-starlette | 3.7.1 | Server-sent events for live updates |
| structlog | 26.1.0 | Structured logging |
| tenacity | 9.2.1 | Retries with backoff |
| typer | 0.29.3 | CLI (`serve`, `doctor`, `record`, `replay`, `models`, `benchmarks`, `healthcheck`) |
| apscheduler | 3.11.3 | Periodic jobs (weekly review, Data Dragon refresh); optional if plain asyncio is enough |

## Python: development

| Package | Version | Purpose |
|---|---|---|
| ruff | 0.17.6 | Lint and format |
| mypy | 2.4.1 | Type checking (strict on domain and services) |
| pytest | 9.2.0 | Tests |
| pytest-asyncio | 1.5.0 | Async tests |
| pytest-cov | 7.1.0 | Coverage |
| respx | 0.23.1 | Mock httpx |
| hypothesis | 6.170.24 | Property tests for metrics |
| polyfactory | 3.5.0 | Test data factories |
| freezegun | 1.5.5 | Time control in tests |
| poethepoet | 0.49.0 | Task runner (`uv run poe check`, etc.) |
| pre-commit | 4.7.0 | Git hooks |

## Frontend: runtime

| Package | Version | Purpose |
|---|---|---|
| react, react-dom | 19.3.1 | UI |
| react-router | 8.5.3 | Tabs as routes |
| @tanstack/react-query | 5.108.4 | Server state |
| zod | 4.6.7 | Runtime validation of API payloads |
| recharts | 3.11.2 | Charts |
| i18next | 27.2.10 | i18n core |
| react-i18next | 18.0.3 | i18n for React |
| lucide-react | 1.83.0 | Icons |
| clsx | 2.1.1 | Class names |
| workbox-window | 7.4.1 | PWA runtime (with vite-plugin-pwa) |

## Frontend: development

| Package | Version | Purpose / compatibility |
|---|---|---|
| typescript | **6.0.3** | Not 7.0.x yet: typescript-eslint 8.74 supports `typescript <6.1`. Revisit when it supports 7 |
| vite | 8.4.0 | Build and dev server |
| @vitejs/plugin-react | 6.3.0 | Requires vite ^8 |
| tailwindcss, @tailwindcss/vite | 4.3.5 | Styling (plugin supports vite ^8) |
| vite-plugin-pwa | 2.0.0 | PWA manifest and service worker (supports vite ^8) |
| eslint | 10.16.0 | Lint |
| @eslint/js | 10.0.1 | Base config |
| typescript-eslint | 8.74.0 | TS lint (eslint ^10 supported) |
| eslint-plugin-react-hooks | 7.1.1 | Hooks rules |
| eslint-plugin-react-refresh | 0.5.8 | Fast-refresh rules (eslint ^9 or ^10) |
| globals | 17.14.0 | ESLint globals |
| prettier | 3.10.1 | Format |
| vitest | 5.1.2 | Unit tests (supports vite ^8) |
| @vitest/coverage-v8 | 5.1.2 | Coverage |
| @testing-library/react | 16.3.3 | Component tests |
| @testing-library/dom | 10.4.2 | Peer of the above |
| @testing-library/jest-dom | 8.0.0 | DOM matchers |
| jsdom | 31.0.1 | Test DOM |
| @playwright/test | 1.65.1 | End-to-end tests against a replayed game |
| @types/react | 19.3.3 | Types |
| @types/react-dom | 19.3.0 | Types |
| @types/node | 26.6.x | Types for Node 26 |

## GitHub Actions

Pin each action to a full commit SHA with the version in a comment, and let the update bot bump them:
`actions/checkout`, `astral-sh/setup-uv`, `actions/setup-node`, `pnpm/action-setup`,
`docker/setup-buildx-action`, `docker/login-action`, `docker/build-push-action`,
`googleapis/release-please-action` (or an equivalent release tool chosen in an ADR).
