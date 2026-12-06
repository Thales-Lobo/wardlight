# Dependencies

Latest stable versions re-checked on **2026-11-29** against PyPI, the npm registry, crates.io, Docker Hub
and GitHub releases (peer dependencies checked too). Manifests declare compatible ranges; lockfiles
(`uv.lock`, `pnpm-lock.yaml`, `desktop/Cargo.lock`) pin exact versions. Before adding anything,
re-check the latest release, prefer what is already here, and record non-obvious choices in an ADR.
Versions stay pinned and change deliberately ([ADR 0009](adr/0009-no-renovate-dependabot-security-updates.md)):
Dependabot opens PRs only for known vulnerabilities, and the end of each milestone has one update pass
(one PR, CI green) that re-checks every entry here.

- `web/package.json` pins exact versions (it is an application).
- pnpm 12 enforces a minimum release age (packages published in the last day are rejected); keep it.
- Container images are pinned by tag and digest (Dockerfile `ARG`s, Compose `image:`).
- Libraries listed below but not yet in a manifest are added in the milestone that needs them.

## Runtimes and tools

| Tool | Version | Notes |
|---|---|---|
| Python | 3.14 (Docker `python:3.14.10-slim-trixie`) | `requires-python = ">=3.14,<3.15"` |
| uv | 0.13.10 | Docker: copy the binary from `ghcr.io/astral-sh/uv:0.13.10` |
| Node.js | 26 LTS (26.13.1) | Build-time only. Docker `node:26.13.1-trixie-slim` |
| pnpm | 12.23.0 | Corepack is not bundled since Node 25. Standalone install or `npm i -g pnpm@12`; `packageManager` pinned in `package.json`; the Docker build installs it with `npm ci` from `packaging/pnpm/` (pinned by hash; same version, checked by a test). `pnpm env` is deprecated in pnpm 12 (use `pnpm runtime`) |
| Rust | 1.100.1 stable | Pinned in `desktop/rust-toolchain.toml` (edition 2024); rustup with `clippy`, `rustfmt` |
| Docker Engine / Desktop | current | Compose **2.24+** required (optional `env_file`, `!reset`, `depends_on.required`); Compose v5 is current (5.2.0 checked) |
| Ollama | 0.40.19 | Image `ollama/ollama:0.40.19` (amd64, arm64) and `0.40.19-rocm`; Ollama for Windows on desktop |
| gitleaks | 8.30.1 | pre-commit hook and CI |
| gh, git, pre-commit | current | Repo automation and hooks |

Linux desktop build prerequisites (for `cargo clippy` of the shell on Linux/WSL; Windows builds run in CI):
`build-essential pkg-config libssl-dev libwebkit2gtk-4.1-dev libayatana-appindicator3-dev librsvg2-dev libxdo-dev`.

## Python: runtime

| Package | Version | Purpose |
|---|---|---|
| fastapi | 0.165.0 | HTTP API and static file serving |
| uvicorn[standard] | 0.55.0 | ASGI server |
| pydantic | 2.14.4 | Models and validation |
| pydantic-settings | 2.16.3 | Configuration from env / `.env` |
| httpx2 | 2.16.2 | HTTP client for Riot API, Live Client, LCU, Data Dragon, Ollama, OpenAI-compatible (Pydantic-maintained continuation of httpx; the Anthropic SDK and Starlette's test client use it; ADR 0008) |
| sqlmodel | 0.0.50 | ORM models (on SQLAlchemy 2.1.9) |
| alembic | 1.20.1 | Database migrations |
| aiosqlite | 0.22.1 | Async SQLite driver |
| anthropic | 2.14.0 | Official Claude SDK |
| sse-starlette | 3.7.1 | Server-sent events |
| structlog | 26.1.0 | Structured logging |
| tenacity | 9.2.1 | Retries with backoff |
| typer | 0.29.3 | Development CLI |
| platformdirs | 4.14.9 | Native-mode data directory |
| keyring | 25.7.0 | Windows Credential Manager (desktop secrets) |
| python-dotenv | 1.2.4 | Reads `.env` secrets in native (development) runs; already a pydantic-settings dependency |
| psutil | 7.2.2 | App CPU / RAM metrics on the System page |
| prometheus-client | 0.26.0 | Optional `/metrics` endpoint (off by default) |

Not used: `httpx` 0.x and `respx` (replaced by httpx2 and its `MockTransport`, ADR 0008); the `ollama`
Python package (plain httpx2 instead, ADR 0005); apscheduler (plain asyncio tasks are enough for the
weekly review and Data Dragon refresh).

## Python: development

| Package | Version | Purpose |
|---|---|---|
| ruff | 0.17.6 | Lint and format |
| mypy | 2.4.1 | Type checking (strict on domain and application) |
| import-linter | 2.17 | Layer boundary contracts |
| pytest | 9.2.0 | Tests |
| pytest-asyncio | 1.5.0 | Async tests |
| pytest-cov | 7.1.0 | Coverage and gates |
| pytest-socket | 0.8.1 | Block network access in tests |
| pytest-timeout | 2.4.0 | Hang protection |
| hypothesis | 6.170.24 | Property tests for metrics |
| trustme | 1.2.1 | Test certificate authorities for real TLS tests of the game adapters (latest, released 2025-01-02; MIT or Apache-2.0) |
| polyfactory | 3.5.0 | Test data factories |
| freezegun | 1.5.5 | Time control in tests |
| types-psutil | 7.2.2.20261122 | Type stubs |
| poethepoet | 0.49.0 | Task runner (`uv run poe check`, etc.) |
| pre-commit | 4.7.0 | Git hooks |
| pip-audit | 2.10.1 | Vulnerability audit |
| pyinstaller | 6.22.3 | Desktop sidecar build (one-folder) |

## Frontend: runtime

| Package | Version | Purpose |
|---|---|---|
| react, react-dom | 19.3.1 | UI |
| react-router | 8.5.3 | Tabs as routes |
| @tanstack/react-query | 5.108.4 | Server state |
| openapi-fetch | 0.17.0 | Typed API client from the generated schema |
| zod | 4.6.7 | Runtime validation at the non-API boundaries |
| recharts | 3.11.3 | Charts |
| i18next | 27.2.10 | i18n core |
| react-i18next | 18.0.3 | i18n for React |
| lucide-react | 1.83.0 | Icons (1.84.0 was inside pnpm's minimum release age on 2026-11-29) |
| clsx | 2.1.1 | Class names |
| @fontsource-variable/inter | 5.3.0 | Self-hosted Inter (no network font loading) |
| workbox-window | 7.4.1 | PWA runtime (with vite-plugin-pwa), Docker/browser mode |
| @tauri-apps/api | 2.13.0 | Desktop shell commands from the UI |
| @tauri-apps/plugin-updater | 2.14.1 | Update check and install |
| @tauri-apps/plugin-autostart | 2.7.0 | Start with Windows |
| @tauri-apps/plugin-notification | 2.8.1 | Optional silent notifications |
| @tauri-apps/plugin-window-state | 2.5.0 | Remembered window size and position |
| @tauri-apps/plugin-opener | 2.7.3 | Open logs/data folder and links |
| @tauri-apps/plugin-process | 2.4.0 | Restart after update |

## Frontend: development

| Package | Version | Purpose / compatibility |
|---|---|---|
| typescript | **6.0.3** | 7.0.2 exists, but typescript-eslint 8.74 supports `typescript <6.1`. Revisit when it supports 7 |
| vite | 8.4.0 | Build and dev server |
| @vitejs/plugin-react | 6.3.0 | Requires vite ^8 |
| tailwindcss, @tailwindcss/vite | 4.3.5 | Styling (plugin supports vite ^8) |
| vite-plugin-pwa | 2.0.0 | PWA manifest and service worker (supports vite ^8) |
| openapi-typescript | 7.13.0 | Generates `schema.d.ts` from FastAPI's OpenAPI. Declares peer `typescript@^5.x`; works with 6.0 (allowed via `pnpm.peerDependencyRules`), CI checks generation |
| eslint | 10.16.0 | Lint |
| @eslint/js | 10.0.1 | Base config |
| typescript-eslint | 8.74.0 | TS lint (eslint ^10 supported) |
| eslint-plugin-react-hooks | 7.1.1 | Hooks rules |
| eslint-plugin-react-refresh | 0.5.8 | Fast-refresh rules |
| eslint-plugin-boundaries | 7.4.5 | Feature-folder boundary rules |
| globals | 17.14.0 | ESLint globals |
| prettier | 3.10.1 | Format |
| vitest | 5.1.2 | Unit tests (supports vite ^8, Node 26) |
| @vitest/coverage-v8 | 5.1.2 | Coverage and gate |
| fast-check | 4.11.0 | Property tests in the frontend (stream parsers); also what OpenSSF Scorecard counts as fuzzing |
| @testing-library/react | 16.3.3 | Component tests |
| @testing-library/dom | 10.4.2 | Peer of the above |
| @testing-library/jest-dom | 8.0.0 | DOM matchers (peer vitest >=5 <6) |
| @testing-library/user-event | 14.6.13 | Interaction tests |
| jsdom | 31.0.1 | Test DOM |
| @playwright/test | 1.65.1 | End-to-end tests against a replayed game |
| @types/react | 19.3.3 | Types |
| @types/react-dom | 19.3.0 | Types |
| @types/node | 26.6.11 | Types for Node 26 |
| @tauri-apps/cli | 2.13.0 | Desktop build |
| markdownlint-cli2 | 0.24.2 | Docs lint (also in CI via its action) |

## Desktop shell (Rust crates)

| Crate | Version | Purpose |
|---|---|---|
| tauri | 2.13.0 | Shell (features: `tray-icon`) |
| tauri-build | 2.8.0 | Build script |
| tauri-plugin-single-instance | 2.5.5 | One instance, focus on relaunch |
| tauri-plugin-window-state | 2.5.0 | Remember window geometry |
| tauri-plugin-autostart | 2.7.0 | Start with Windows (off by default) |
| tauri-plugin-notification | 2.8.1 | Silent notifications (off by default) |
| tauri-plugin-updater | 2.14.1 | Signed updates from GitHub Releases |
| tauri-plugin-opener | 2.7.3 | Open folders and links |
| tauri-plugin-process | 2.4.0 | Restart after update |
| tauri-plugin-log | 2.10.2 | Shell logs into the logs folder |
| serde, serde_json | 1.0.229, 1.0.154 | Config and IPC |
| getrandom | 0.4.3 | Per-launch API token (OS randomness) |
| tokio | 1.54.1 | `watch` channel and timeouts for the sidecar handshake (`sync`, `time`) |
| log | 0.4.35 | Logging facade for `tauri-plugin-log` |

The sidecar is spawned with `std::process::Command` (one-folder build as a bundle resource), so
`tauri-plugin-shell` is not needed.

## GitHub Actions

Pinned to full commit SHAs with the version in a comment (checked 2026-11-29); bumped in the milestone
update pass or by Dependabot security updates.

| Action | Version | SHA |
|---|---|---|
| actions/checkout | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| astral-sh/setup-uv | v10.4.0 | `1db35dd8eee11c5894872e0b383ae6c406cf738d` |
| actions/setup-node | v7.1.0 | `949feb2413d6458794dcd2491c4babbbce0c15c1` |
| pnpm/action-setup | v6.1.1 | `73e46992e05b19abd31f2f3c20e0e7370d762115` |
| docker/setup-buildx-action | v4.4.1 | `f87e5991a6d7451dcb8d9637bfbc97413f497069` |
| docker/setup-qemu-action | v4.4.0 | `99012661954931238ded8c8b007157a8430204e1` |
| docker/login-action | v4.8.0 | `8aa5831fb8d48d8f76594c7ddde61ae58019f550` |
| docker/metadata-action | v6.2.0 | `dc802804100637a589fabce1cb79ff13a1411302` |
| docker/build-push-action | v7.4.0 | `c3c9e263c25d99ce0380d002d59b67737d91b0dc` |
| googleapis/release-please-action | v5.0.0 | `45996ed1f6d02564a971a2fa1b5860e934307cf7` |
| Swatinem/rust-cache | v2.9.3 | `d1527c8f67ef9af357290475d4af4b0fab8f12e0` |
| tauri-apps/tauri-action | action-v1.0.0 | `1deb371b0cd8bd54025b384f1cd735e725c4060f` |
| lycheeverse/lychee-action | v2.9.0 | `e7477775783ea5526144ba13e8db5eec57747ce8` |
| DavidAnson/markdownlint-cli2-action | v25.1.0 | `3ce8f712b5d8f31acd8e201be6d97e3d2bb23eb7` |
| actions/setup-python | v7.1.0 | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` |
| actions/upload-artifact | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| actions/download-artifact | v8.0.2 | `9000827ccba6bdab643e8b6fd33ac0654aef8333` |
| gitleaks/gitleaks-action | v3.0.0 | `e0c47f4f8be36e29cdc102c57e68cb5cbf0e8d1e` |
| actions/attest-build-provenance | v4.2.2 | `4d101475d8b20a2381f78447822ac1eab6504dd8` |
| github/codeql-action (init, analyze, upload-sarif) | v4.39.5 | `915412ff23e8b7659517e607487dbeae018f2934` |
| ossf/scorecard-action | v2.6.0 | `23f22cd43608bae7a1f1fa2603d7314dee9538a5` |
| anchore/sbom-action | v0.24.4 | `dfcb83b97731532d72be422cbc51ee64adb6fd56` |

The local composite action is referenced as `$/.github/actions/desktop-build` (self-repository syntax,
resolved from the running workflow's commit rather than the checked-out workspace).

## pre-commit hooks

| Repo | Rev |
|---|---|
| pre-commit/pre-commit-hooks | v6.0.0 |
| gitleaks/gitleaks | v8.30.1 |
| zizmorcore/zizmor-pre-commit | v1.33.1 (`--offline`) |
| compilerla/conventional-pre-commit | v4.5.0 |
| astral-sh/ruff-pre-commit | v0.17.6 |
