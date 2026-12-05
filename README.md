# Wardlight

**A self-hosted AI coach for League of Legends.** A game plan before you load in, a live read of the
match while you play, and an honest review when it ends, built only from official Riot data and
running on your own machine.

[![CI](https://github.com/Thales-Lobo/wardlight/actions/workflows/ci.yml/badge.svg)](https://github.com/Thales-Lobo/wardlight/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Thales-Lobo/wardlight/actions/workflows/codeql.yml/badge.svg)](https://github.com/Thales-Lobo/wardlight/actions/workflows/codeql.yml)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/Thales-Lobo/wardlight/badge)](https://scorecard.dev/viewer/?uri=github.com/Thales-Lobo/wardlight)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-informational.svg)

> **Status: pre-alpha.** The foundation is in place and the data layer is being built (milestone M1).
> Progress: [`docs/PLAN.md`](docs/PLAN.md).

![Wardlight's Game tab during a match, as a concept: live options with reasons, the build with
situational items, your pace against targets and the plan by phase](docs/assets/hero-concept.webp)

<sub>Concept from the design mockup (`docs/design/mockup.html`). Real screenshots replace it as the
screens are built.</sub>

## Highlights

- **Pre-game plan.** From champion select: the matchup, a build with situational branches, runes,
  summoner spells and skill order, and the two or three things to focus on this game.
- **Live read, as options.** During the match, 2–3 options with the reason for each, updated as the game
  changes, plus your pace against targets (CS, kill participation, deaths, vision). Never orders.
- **Post-game review.** The match and its timeline compared with champion benchmarks and your own
  baseline, in a short review that updates your profile.
- **Progress over time.** Trends, champion pool and session habits, with reminders of the limits you set.
- **Your AI, your budget.** Pick the model per feature: a local model through Ollama (free) or Claude
  with your own key. Every call is tracked with its real cost, and a monthly budget falls back to local.
- **Private by default.** Runs on your computer. No telemetry, no account, no hosted service.

## How it works

```mermaid
flowchart LR
  CS["Champion select"] --> Plan["Pre-game plan<br/>build · runes · focus"]
  Plan --> Live["In game: live read<br/>2–3 options with reasons"]
  Live --> Review["After the game: review<br/>benchmarks and your baseline"]
  Review --> Profile["Profile and trends"]
  Profile -. "next game" .-> Plan
  Riot[("Official Riot data<br/>Live Client · LCU · Riot API · Data Dragon")] --> Plan & Live & Review
  AI["AI of your choice per feature<br/>local Ollama or Claude"] --> Plan & Live & Review
```

Wardlight follows your League client in the background: it notices champion select, the loading
screen, the game and its end, and each feature reacts on its own. Game data always comes from Riot's
APIs and Data Dragon; the AI only chooses among real options and explains them, and every answer is
validated before you see it. The details are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Fair play by design

Wardlight uses only Riot's official APIs. It never reads game memory, never shows information you would
not have, never tracks enemy cooldowns or timers and never acts for you. It never changes anything in
your client either, so runes and builds are shown, not imported. The rules and their tests are in
[`docs/RIOT_POLICY.md`](docs/RIOT_POLICY.md).

## Install (Windows desktop app)

> The first installable build is planned for the end of milestone M1.

1. Download `Wardlight_<version>_x64-setup.exe` from
   [Releases](https://github.com/Thales-Lobo/wardlight/releases) and run it. No admin rights needed.
2. The installer is not code-signed yet, so Windows SmartScreen may say *"Windows protected your PC"*.
   Choose **More info → Run anyway**. You can check the file against the SHA-256 on the release page.
3. Open Wardlight and follow the setup wizard: your Riot ID, your own Riot API key from
   <https://developer.riotgames.com>, and the AI you want (local through
   [Ollama](https://ollama.com/download), Claude with your own key, or both).

Then just play: Wardlight sits in the tray and shows the plan, the live read and the review on its own.

## Run with Docker (development and self-hosting)

Requirements: Docker with Compose 2.24+, League of Legends on the same machine for live features, a
Riot API key, and optionally a Claude API key.

```bash
git clone https://github.com/Thales-Lobo/wardlight.git
cd wardlight
cp .env.example .env    # then edit it; on WSL use mirrored networking (docs/DEPLOYMENT.md)
docker compose up -d
```

Open <http://127.0.0.1:8765>. How containers reach the game depends on your setup (Docker Desktop,
Docker Engine in WSL, macOS): see [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). The System page explains
any connection problem and how to fix it.

## FAQ

**Is this allowed by Riot?** Wardlight is built to stay within Riot's developer policies: official APIs
only, no memory reading, no automation, no hidden information
([`docs/RIOT_POLICY.md`](docs/RIOT_POLICY.md)). It isn't endorsed by Riot Games.

**Do I need my own Riot API key?** Yes. Wardlight bundles no key. A development key from the Riot
Developer Portal works but expires every 24 hours; a personal key lasts longer.

**Does it cost anything?** The app is free and open source. Local models through Ollama are free. Claude
is billed by Anthropic to your own key; Wardlight shows every call's cost and enforces the monthly
budget you set.

**What leaves my computer?** Requests to Riot's APIs, update checks to GitHub Releases, and, only if you
choose Claude for a feature, that feature's prompt. Prompts never contain your keys or other players'
names. There is no telemetry.

**Which platforms are supported?** The desktop app targets Windows first. Docker and native mode serve
development and self-hosting on Linux, WSL and macOS.

**Why does Windows warn about the installer?** It is not code-signed yet. Free signing for open-source
projects is planned; until then, compare the installer with the SHA-256 published on the release page.

**Can I contribute?** Wardlight is a personal project, so external issues and pull requests aren't
accepted. Forks are welcome under the license ([`CONTRIBUTING.md`](CONTRIBUTING.md)). Report security
issues privately ([`SECURITY.md`](SECURITY.md)).

## Documentation

| Document | Contents |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | Status, work queue, requests, next steps |
| [`docs/SPEC.md`](docs/SPEC.md) | Product specification and milestones |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Layers, flows, data formats, schema |
| [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md) | Assets, trust boundaries, threats and mitigations |
| [`docs/RIOT_POLICY.md`](docs/RIOT_POLICY.md) | What the app may and may not do |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Desktop app, Docker, runtime modes, GPU |
| [`docs/TESTING.md`](docs/TESTING.md) | Tests, quality gates, evals, performance budgets |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Design system, layouts, window and tray behavior |
| [`docs/DEPENDENCIES.md`](docs/DEPENDENCIES.md) | Verified dependency versions |
| [`docs/adr/`](docs/adr/) | Architecture decision records |

## License

[Apache License 2.0](LICENSE).

## Legal

Wardlight isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone
officially involved in producing or managing Riot Games properties. Riot Games, and all associated
properties are trademarks or registered trademarks of Riot Games, Inc.
