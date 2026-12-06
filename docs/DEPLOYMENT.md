# Deployment and runtime modes

Wardlight ships as a **desktop app** for players (ADR 0002). Docker Compose remains for development,
CI end-to-end tests and advanced self-hosting; native `uv run` is for development. The backend is the
same in all three; only how it reaches the game, Ollama and the secrets differs.

The tricky part is reaching what lives on the **gaming machine's loopback interface**: the Live Client
Data API (`127.0.0.1:2999`), the League Client API (random port announced in the `lockfile`) and, on
Windows, Ollama for Windows (`127.0.0.1:11434`). All three listen on Windows `127.0.0.1` only.

## 1. Desktop app (default for players)

- **Install:** download `Wardlight_<version>_x64-setup.exe` from GitHub Releases. Per-user install
  (no admin rights), Start menu entry. The build is not code-signed yet, so Windows SmartScreen shows
  "Windows protected your PC": choose *More info → Run anyway*. The README explains this.
- **Runs natively on Windows**, so it reaches the Live Client, the LCU and Ollama for Windows directly
  on `127.0.0.1`. The LCU lockfile is looked for in the default install folder
  (`C:\Riot Games\League of Legends`); the first-run wizard (#18) will detect other folders (default
  paths and `C:\ProgramData\Riot Games\RiotClientInstalls.json`) and Ollama.
- **Data:** `%LOCALAPPDATA%\io.github.thales-lobo.wardlight\` (database, raw Riot responses, caches,
  recordings, `logs\`). Secrets are in Windows Credential Manager, not in that folder.
- **Uninstall** (Settings → Apps, or the Start menu): keeps the data folder unless "delete app data" is
  ticked.
- **Updates:** the app checks GitHub Releases for a signed update manifest and asks before installing.
- **Local AI:** install [Ollama for Windows](https://ollama.com/download) (the wizard can open the
  installer or run `winget install Ollama.Ollama` with consent). Models are pulled from the UI.

### Building the desktop app

- Sidecar: PyInstaller **one-folder** build of the backend (`packaging/wardlight-server.spec`), not
  one-file (fewer antivirus false positives, faster start). Output is bundled as a Tauri resource.
- Shell: Tauri 2 (`desktop/`), Rust toolchain pinned in `desktop/rust-toolchain.toml`, bundler NSIS with
  `installMode: currentUser`.
- CI builds the installer on `windows-latest`, runs the packaging smoke test
  ([`TESTING.md`](TESTING.md#2-test-pyramid)) and reports the installer size. Releases attach the
  installer and the updater manifest (`latest.json`) to the GitHub Release.
- Updater signing: the Tauri updater key pair is generated once; the private key and its password live
  only in GitHub Actions secrets (`TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`) and
  the maintainer's password manager. The public key is in `desktop/tauri.conf.json`.
- Code signing: none yet. The plan for free signing through SignPath Foundation (eligibility, work left,
  draft application) is in [`CODE_SIGNING.md`](CODE_SIGNING.md).
- Build steps (CI uses `.github/actions/desktop-build`; locally on Windows the same commands work):
  1. `uv sync --group desktop` then `uv run poe sidecar` → `build/sidecar/wardlight-server/`;
  2. `uv run python packaging/smoke_test.py build/sidecar/wardlight-server/wardlight-server.exe serve`
     (handshake, token and Host checks, and the database migrated at startup);
  3. `pnpm -C web build` → `web/dist/` (the shell bundles it; there is no `beforeBuildCommand`);
  4. `TAURI_APP_PATH=desktop web/node_modules/.bin/tauri build` → NSIS installer in
     `desktop/target/release/bundle/nsis/`. PR builds pass
     `--config '{"bundle":{"createUpdaterArtifacts":false}}'` (no signing key needed).
- Development of the shell: run `pnpm -C web dev`, then on Windows
  `WARDLIGHT_SIDECAR="uv run --project <repo> wardlight" TAURI_APP_PATH=desktop web/node_modules/.bin/tauri dev`
  (`WARDLIGHT_SIDECAR` replaces the bundled sidecar with a development command).
- Every CI run uploads the unsigned installer as the `wardlight-windows-installer` artifact (14 days).
  Releases attach the signed installer, its `.sig` and `.sha256`, `latest.json` and a CycloneDX SBOM
  (`wardlight-<version>-sbom.cdx.json`). The release build uses no caches and runs in the `release`
  environment, the only place that holds the updater signing key (`docs/SECURITY_MODEL.md` §4).
- Release flow: release-please keeps one release PR open with the changelog and the next version in
  every version file (`release-please-config.json`, including `info.version` of the committed OpenAPI
  schema). Only the maintainer merges it, since merging publishes a public release. The PR is opened
  with `GITHUB_TOKEN`, so GitHub holds its `pull_request` runs for approval ("Action required"); the
  release workflow instead dispatches `CI` on the PR branch, and that run provides the required `ok`
  check. The held runs can be ignored, and approving them does no harm.

## 2. Docker (development, CI, self-hosting)

### 2.1 Runtime modes

```mermaid
flowchart TB
  subgraph Win["Windows host"]
    LoL["League client and game<br/>LCU and Live Client on 127.0.0.1"]
    OllamaWin["Ollama for Windows :11434"]
    Desk["Desktop app (players)"]
    C1["C: native on Windows<br/>uv run wardlight serve"]
    A["A: Docker Desktop<br/>host.docker.internal"]
    subgraph WSL["WSL2 distro"]
      B["B: Docker Engine, host network<br/>and mirrored networking"]
      C2["C: native in WSL<br/>mirrored networking"]
      D["D: default NAT networking"]
    end
  end
  Desk --> LoL
  C1 --> LoL
  B --> LoL
  B --> OllamaWin
  C2 --> LoL
  A -. "to verify" .-> LoL
  D -. "not reachable" .-> LoL
```

| Mode | Live Client URL | LCU lockfile | Ollama | Status (2026-11-29) |
|---|---|---|---|---|
| **A. Docker Desktop** (Windows WSL2 backend, or macOS) | `https://host.docker.internal:2999` | mount the game folder read-only at `/lol`; LCU host `WARDLIGHT_LCU_HOST=host.docker.internal` (to verify) | container, or host via `host.docker.internal:11434` | To verify with the doctor's live probe |
| **B. Docker Engine inside WSL2, mirrored networking** | `https://127.0.0.1:2999` with `network_mode: host` (`compose.hostnet.yaml`) | mount `/mnt/c/Riot Games/League of Legends` at `/lol` | Ollama for Windows at `http://127.0.0.1:11434` | **Verified**: a host-network container reaches the LCU and Ollama for Windows on `127.0.0.1`; a bridge-network container does not (also not via `host.docker.internal`) |
| **C. Native** (`uv run wardlight serve`) on Windows, or inside WSL with mirrored networking | `https://127.0.0.1:2999` | default install folder (`C:/Riot Games/League of Legends`, or `/mnt/c/...` in WSL), else `WARDLIGHT_LCU_LOCKFILE` | `http://127.0.0.1:11434` | Development |
| D. Docker Engine or native inside WSL2 with default NAT networking | not reachable | lockfile readable, API not reachable | not reachable | **Verified unsupported** for live data and the LCU (post-game still works) |

Notes:

- Mirrored networking needs Windows 11 22H2 or later. Enable it in `%UserProfile%\.wslconfig`, then run
  `wsl --shutdown` and start the distro again (the doctor and `wardlight setup` can add the setting
  but never restart WSL):

  ```ini
  [wsl2]
  networkingMode=mirrored
  ```

- In mode B the app container shares the WSL network namespace: Compose `ports:` do not apply; the app
  binds `127.0.0.1:${WARDLIGHT_PORT}` itself and Windows reaches it at the same address. If you also
  run the Ollama container in mode B, publish it on another port (`127.0.0.1:11435`) to avoid clashing
  with Ollama for Windows, or disable the `local-llm` profile.
- Whether a Windows service bound to `127.0.0.1` answers through `host.docker.internal` in Docker
  Desktop (mode A) is unverified; the doctor's live probe reports it and suggests mode B or C.
- TLS: Live Client and LCU certificates chain to `certs/riotgames.pem`. With a host name other than
  `127.0.0.1` (mode A), chain verification stays on and only the host-name check is relaxed. The LCU
  certificate (CN `rclient`) never matches a host name, so its host-name check is always relaxed.

### 2.2 Compose files (repository root)

- `compose.yaml`: services `app` and `ollama` (the latter in the `local-llm` profile); named volumes
  `wardlight-data` and `ollama-models`; `app` published on `127.0.0.1:${WARDLIGHT_PORT:-8765}`; health
  checks; image tags pinned.
- `compose.gpu.yaml`: gives `ollama` NVIDIA GPUs (NVIDIA Container Toolkit on Docker Engine; built in
  with Docker Desktop's WSL2 backend).
- `compose.amd.yaml`: `ollama/ollama:<version>-rocm` with `/dev/kfd` and `/dev/dri`, for **native Linux**
  with ROCm v7. It does not work inside WSL (see 2.3).
- `compose.hostnet.yaml`: mode B (`network_mode: host` for `app`).
- `.env.example`: every variable documented, including `COMPOSE_FILE` and `COMPOSE_PROFILES`, so users
  pick overrides by editing one file. `wardlight setup` writes `.env` for you. Requires Compose 2.24+.
- API keys: paste them in Settings > API keys (an owner-only `secrets.json` in the `wardlight-data`
  volume), or provide them read-only through `.env` (`WARDLIGHT_RIOT_API_KEY=…`), a
  `WARDLIGHT_<NAME>_FILE` path, or a Compose secret named `wardlight_<name>` (mounted at
  `/run/secrets/`). Read-only sources win and the UI says where each key comes from.
- Hardening: the app runs as a non-root user with a read-only root filesystem, `/tmp` as tmpfs, all
  capabilities dropped and `no-new-privileges`. Mode B verified on 2026-11-29: Windows reaches the
  app at `http://127.0.0.1:8765`.

### 2.3 GPU for local models

- **NVIDIA:** `compose.gpu.yaml`. Docker Desktop on Windows exposes NVIDIA GPUs through WSL2; Docker
  Engine needs the NVIDIA Container Toolkit.
- **AMD on Linux:** `compose.amd.yaml` (ROCm v7 driver on the host; Ollama's docs list the RX 9000 series
  as supported on Linux).
- **AMD on Windows / WSL:** WSL exposes GPUs only through `/dev/dxg` (no `/dev/kfd` or `/dev/dri`), so
  containers in WSL cannot use an AMD GPU. Use **Ollama for Windows** and point Wardlight at
  `http://127.0.0.1:11434` (mode B or C, or the desktop app). Verified on 2026-11-29: Ollama 0.40.19
  for Windows used an RX 9070 XT (gfx1201, 16 GB) through ROCm v7.1 without extra settings, although
  Ollama's GPU page lists the RX 9000 series only for Linux; Vulkan (`OLLAMA_VULKAN`) is the fallback.
- **macOS:** containers cannot use the Apple GPU: run Ollama natively and point Wardlight at
  `http://host.docker.internal:11434`.

### 2.4 Container image

- Multi-stage `Dockerfile`: stage 1 builds the web app with Node 26 LTS and pnpm; stage 2 is
  `python:3.14-slim` with uv (binary copied from the official uv image) installing locked dependencies
  (`uv sync --frozen --no-dev`) and the built web assets.
- Non-root user, data in `/data`, `HEALTHCHECK` via `wardlight healthcheck` (no curl), OCI labels,
  `.dockerignore`. Base images pinned by tag and digest, updated in the milestone dependency pass.
- CI builds the image on every PR; releases publish `ghcr.io/thales-lobo/wardlight` for amd64 and arm64.

## 3. Local model lifecycle

- When the configured local model is missing, the UI offers to pull it and shows progress (Ollama
  `/api/pull`); the same is available as `wardlight models pull <name>` for development.
- The Models & Costs tab lists, installs, deletes and benchmarks models through the Ollama API.
- Users who already run Ollama (or LM Studio / llama.cpp) elsewhere disable the `local-llm` profile and
  set `WARDLIGHT_OLLAMA_URL` or the OpenAI-compatible base URL.

## 4. Development

- Toolchain: Python 3.14 with [uv](https://docs.astral.sh/uv/), Node 26 LTS with
  [pnpm](https://pnpm.io/) 12, and Rust through rustup for the desktop shell (pinned in
  `desktop/rust-toolchain.toml`); Docker is optional. Commands are in [`CLAUDE.md`](../CLAUDE.md).
- Day-to-day development runs natively in WSL or Linux with `uv` and `pnpm` (fast reloads); tests never
  need the game or the network.
- `wardlight setup` (idempotent, dry run first) detects the OS, WSL networking mode, Docker type and GPU
  access, finds the League folder, picks the runtime mode, writes `.env`, can add
  `networkingMode=mirrored` to `.wslconfig` (backup and merge, never `wsl --shutdown`) and ends by
  running the doctor.
- Integration with a real game uses mode B or C (or a desktop build). The doctor's live probe tells which
  route works.
- Line endings: `.gitattributes` with `* text=auto eol=lf` so Windows and WSL checkouts behave the same.
