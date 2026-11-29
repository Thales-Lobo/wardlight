# Deployment and runtime modes

Wardlight must run the same way for everyone. Docker Compose is the default; native mode exists for
development and for setups where containers cannot reach the game.

The tricky part is not Wardlight itself but reaching two things that live on the **gaming machine's
loopback interface**: the Live Client Data API (`127.0.0.1:2999`) and the League Client API (random port
announced in the `lockfile`). Every mode below is about how a container gets there.

## 1. Runtime modes

| Mode | Live Client URL | LCU lockfile | Status |
|---|---|---|---|
| **A. Docker Desktop** (Windows with WSL2 backend, or macOS) | `https://host.docker.internal:2999` | Mount the game folder read-only at `/lol` | Default. Validate with `wardlight doctor` in M1 |
| **B. Docker Engine inside WSL2**, mirrored networking | `https://127.0.0.1:2999` with `network_mode: host` | Mount `/mnt/c/Riot Games/League of Legends` at `/lol` | Supported. Needs Windows 11 22H2+ and `networkingMode=mirrored` |
| **C. Native** (`uv run wardlight serve` on the gaming machine) | `https://127.0.0.1:2999` | Read from the install folder | Always works. Recommended fallback |
| D. Docker Engine inside WSL2, default NAT networking | Not reachable | — | Not supported for live data (post-game still works) |

Notes:
- Docker's docs describe `host.docker.internal` as the way to reach host services from Docker Desktop.
  Whether a Windows service bound only to `127.0.0.1` answers through it must be verified on a real
  machine during M1; the doctor reports the result and suggests mode B or C if it fails.
- In WSL2 mirrored mode, Microsoft documents that Linux can reach Windows servers through `127.0.0.1`.
  A container on the host network inherits that. Enable it in `%UserProfile%\.wslconfig`:
  ```ini
  [wsl2]
  networkingMode=mirrored
  ```
  then run `wsl --shutdown` and start the distro again.
- In default NAT mode, Windows services bound to `127.0.0.1` are not reachable from WSL. Wardlight
  detects this and explains the options instead of failing silently.
- TLS: verify the Live Client and LCU certificates against Riot's root certificate. When connecting through
  a host name other than `127.0.0.1` (mode A), keep chain verification and relax only host-name checking.

## 2. Compose layout (target)

Files at the repository root:
- `compose.yaml`: services `app` and `ollama` (the latter in the `local-llm` profile).
- `compose.gpu.yaml`: override that gives `ollama` access to NVIDIA GPUs.
- `compose.hostnet.yaml`: override for mode B (`network_mode: host` for `app`).
- `.env.example`: every variable documented; `COMPOSE_PROFILES=local-llm` and `COMPOSE_FILE` set there
  so users enable GPU or host networking by editing one file.

Sketch (Claude Code finalizes it, pins image tags and adds health checks):

```yaml
name: wardlight
services:
  app:
    build: .
    image: ghcr.io/OWNER/wardlight:${WARDLIGHT_VERSION:-latest}
    env_file: .env
    environment:
      WARDLIGHT_DATA_DIR: /data
      WARDLIGHT_LIVE_CLIENT_URL: ${WARDLIGHT_LIVE_CLIENT_URL:-https://host.docker.internal:2999}
      WARDLIGHT_LCU_LOCKFILE: /lol/lockfile
      WARDLIGHT_OLLAMA_URL: ${WARDLIGHT_OLLAMA_URL:-http://ollama:11434}
    ports:
      - "127.0.0.1:${WARDLIGHT_PORT:-8765}:8000"
    volumes:
      - wardlight-data:/data
      - "${LOL_INSTALL_DIR:-./.lol-not-configured}:/lol:ro"   # doctor explains when unset
    extra_hosts:
      - "host.docker.internal:host-gateway"
    depends_on:
      ollama:
        condition: service_healthy
        required: false
    restart: unless-stopped

  ollama:
    image: ollama/ollama:PINNED_TAG
    profiles: ["local-llm"]
    volumes:
      - ollama-models:/root/.ollama
    healthcheck:
      test: ["CMD", "ollama", "list"]
      interval: 15s
      retries: 10
    restart: unless-stopped

volumes:
  wardlight-data:
  ollama-models:
```

`compose.gpu.yaml` (Compose GPU device reservation):

```yaml
services:
  ollama:
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]
```

## 3. Local model lifecycle

- On first start (or when the configured model is missing) the app asks Ollama to pull the default local
  model and shows progress in the UI; the same is available as `wardlight models pull <name>`.
- The Models & Costs tab lists, installs, deletes and benchmarks models through the Ollama API.
- Users who already run Ollama (or LM Studio / llama.cpp) elsewhere remove the `local-llm` profile and set
  `WARDLIGHT_OLLAMA_URL` or the OpenAI-compatible base URL.
- GPU support:
  - Docker Desktop on Windows exposes NVIDIA GPUs to containers through the WSL2 backend.
  - Docker Engine inside WSL or on Linux needs the NVIDIA Container Toolkit.
  - macOS containers cannot use the Apple GPU: run Ollama natively and point Wardlight at
    `http://host.docker.internal:11434`.
  - AMD: check Ollama's ROCm image support for the user's platform before documenting it.

## 4. Container image (target)

- Multi-stage `Dockerfile`: stage 1 builds the web app with Node 26 LTS and pnpm; stage 2 is a slim
  Python image with uv that installs locked dependencies (`uv sync --frozen --no-dev`) and copies the
  built web assets.
- Runs as a non-root user, data in `/data`, `HEALTHCHECK` using a built-in `wardlight healthcheck`
  command (no curl needed), OCI labels, `.dockerignore`.
- Base images pinned by tag in the Dockerfile and by digest through automated update PRs.
- CI builds the image on every PR; releases publish to GitHub Container Registry.

## 5. Development

- Day-to-day development runs natively in WSL or Linux with `uv` and `pnpm` (fast reloads); tests never need
  the game or the network.
- Integration with a real game uses mode A, B or C depending on the developer's machine. The doctor tells
  which one works.
- Line endings: `.gitattributes` with `* text=auto eol=lf` so Windows and WSL checkouts behave the same.
