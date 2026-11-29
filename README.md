# Wardlight

Self-hosted AI coach for League of Legends: game plans, live options and post-game reviews.

[![CI](https://github.com/Thales-Lobo/wardlight/actions/workflows/ci.yml/badge.svg)](https://github.com/Thales-Lobo/wardlight/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

> **Status: pre-alpha, under active development.** Follow progress in [`docs/PLAN.md`](docs/PLAN.md).

## What it does

- **Before the game:** builds a plan from champion select (matchup tips, a build with situational
  branches, and your current focus points).
- **During the game:** a live card that adapts to the match, always as 2–3 options with the reason, plus
  your own pace against targets (CS, KP, deaths, vision).
- **After the game:** fetches the match and timeline, compares you with champion benchmarks, writes a
  short review and updates your profile.
- **Over time:** trends, champion pool and session habits (with reminders of the limits you set).
- **Your choice of AI per feature:** a local model through Ollama (free), or Claude Haiku, Sonnet or
  Opus, with spend tracking, projections and a monthly budget.

Everything runs on your machine. The only outside calls are to Riot's APIs and, if you choose it, the
Claude API.

## Fair play by design

Wardlight only uses Riot's official APIs, never reads game memory, never shows information you would
not have, never tracks enemy cooldowns and never acts for you. In-game advice is always a set of
options, not orders. See [`docs/RIOT_POLICY.md`](docs/RIOT_POLICY.md).

## Install (Windows desktop app)

> The first installable builds arrive with milestone M1.

1. Download `Wardlight_<version>_x64-setup.exe` from
   [Releases](https://github.com/Thales-Lobo/wardlight/releases) and run it. No admin rights needed.
2. The installer is not code-signed yet, so Windows SmartScreen may say *"Windows protected your PC"*.
   Choose **More info → Run anyway**. You can check the file against the SHA-256 on the release page.
3. Open Wardlight and follow the setup wizard: your Riot ID, a Riot API key from
   <https://developer.riotgames.com>, and the AI you want (local through
   [Ollama](https://ollama.com/download), Claude with your own key, or both).

Then just play: Wardlight follows your client in the background (tray icon) and shows the plan, the
live read and the review on its own.

## Run with Docker (advanced)

For development, testing or self-hosting. Requirements: Docker with Compose 2.24+, League of Legends on
the same machine (for live features), a Riot API key, optionally a Claude API key.

```bash
git clone https://github.com/Thales-Lobo/wardlight.git
cd wardlight
cp .env.example .env    # then edit it; on WSL use mirrored networking (see docs/DEPLOYMENT.md)
docker compose up -d
```

Open <http://127.0.0.1:8765>. Reaching the game from containers depends on your setup (Docker Desktop,
Docker Engine in WSL, macOS): see [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). The System page explains
any connection problem with a fix.

## Documentation

| Document | Contents |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | Status, milestone plans, next steps |
| [`docs/SPEC.md`](docs/SPEC.md) | Product specification and milestones |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Layers, ports, data formats, schema |
| [`docs/TESTING.md`](docs/TESTING.md) | Tests, quality gates, evals, performance budgets |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Desktop app, Docker, runtime modes, GPU |
| [`docs/RIOT_POLICY.md`](docs/RIOT_POLICY.md) | What the app may and may not do |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Design system, layouts, window and tray behavior |
| [`docs/DEPENDENCIES.md`](docs/DEPENDENCIES.md) | Verified dependency versions |
| [`docs/adr/`](docs/adr/) | Architecture decision records |

## Contributing

Wardlight is a personal project: external issues and pull requests aren't accepted, but forks are
welcome under the license ([`CONTRIBUTING.md`](CONTRIBUTING.md)). Report security issues privately
([`SECURITY.md`](SECURITY.md)).

## License

[Apache License 2.0](LICENSE).

## Legal

Wardlight isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone
officially involved in producing or managing Riot Games properties. Riot Games, and all associated
properties are trademarks or registered trademarks of Riot Games, Inc.
