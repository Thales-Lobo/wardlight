# ADR 0002: Desktop-first distribution (Tauri 2 shell + PyInstaller sidecar)

- Date: 2026-11-29
- Status: accepted (supersedes the "Docker Compose as the default runtime" part of ADR 0001)

## Context

Players must never need a terminal. Docker needs a terminal, a container runtime and, on Windows with
WSL, special networking to reach the game's loopback APIs (`docs/DEPLOYMENT.md`). The game runs on
Windows (macOS later), so a native app on that machine reaches the Live Client, the LCU and Ollama for
Windows on `127.0.0.1` with no setup.

## Decision

- The primary distribution is a native desktop app, Windows first.
- **Tauri 2** shell around the existing React UI. It stays thin: window, tray, single instance,
  autostart, notifications, updater, and supervision of the backend. No business logic.
- The Python backend is bundled as a **PyInstaller one-folder** sidecar (not one-file: fewer antivirus
  false positives and no unpack-to-temp on every start), shipped as a bundle resource and started by
  the shell.
- The sidecar binds a random free port on `127.0.0.1` and requires a per-launch token that only the
  webview receives (ADR 0006).
- **NSIS per-user installer** (no admin rights); the uninstaller keeps user data unless chosen.
- **Auto-update** with the Tauri updater and signed manifests on GitHub Releases.
- Unsigned builds at first; free open-source signing is evaluated later with the maintainer's approval.
- Docker Compose stays for development, CI end-to-end tests and self-hosting; native `uv run` for
  development.
- A walking skeleton (installable build that shows the shell) lands early in M1 so real builds can be
  tested as features land.

## Alternatives considered

- **Electron:** larger installers (~100 MB more), higher memory; no benefit for a thin shell.
- **Pure Python GUI (pywebview, Qt):** weaker installer/updater story, harder tray and single-instance
  handling, larger Qt footprint.
- **Rewriting the backend in Rust/TypeScript:** loses the Python data stack and LLM SDKs; not justified.
- **PyInstaller one-file / Nuitka:** one-file triggers antivirus heuristics and is slower to start;
  Nuitka adds a C toolchain to CI for little gain at this stage.

## Consequences

- CI needs a `windows-latest` job (PyInstaller build, Tauri build, clippy, smoke test, size report).
- A Rust toolchain is part of the development setup (`desktop/rust-toolchain.toml`).
- The updater signing key must be generated once and kept in GitHub secrets and the maintainer's
  password manager; losing it breaks updates for installed users.
- SmartScreen warns on unsigned installers; the README explains it.
