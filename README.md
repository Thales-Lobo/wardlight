# Wardlight

Self-hosted AI coach for League of Legends: game plans, live options and post-game reviews.

> **Status: pre-alpha, under active development.** The documents in `docs/` describe what is being built.

## What it does

- **Before the game:** builds a plan from champion select (matchup tips, a build with situational branches,
  and your current focus points).
- **During the game:** a live card that adapts to the match, always as 2–3 options with the reason, plus
  your own pace against targets (CS, KP, deaths, vision).
- **After the game:** fetches the match and timeline, compares you with champion benchmarks, writes a short
  review and updates your profile.
- **Over time:** trends, champion pool and session habits (stop when you said you would).
- **Your choice of AI per feature:** a local model through Ollama, or Claude Haiku, Sonnet or Opus, with
  spend tracking, projections and a monthly budget.

Everything runs on your machine. The only outside calls are to Riot's APIs and, if you choose it, the
Claude API.

## Fair-play by design

Wardlight only uses Riot's official APIs, never reads game memory, never shows information you would not
have, never tracks enemy cooldowns and never acts for you. In-game advice is always a set of options, not
orders. See [`docs/RIOT_POLICY.md`](docs/RIOT_POLICY.md).

## Quick start (Docker)

Requirements: Docker with Compose v2, League of Legends on the same machine, a Riot API key from
<https://developer.riotgames.com>, and optionally a Claude API key.

```bash
git clone https://github.com/OWNER/wardlight.git
cd wardlight
cp .env.example .env        # set LOL_INSTALL_DIR and, if you have an NVIDIA GPU, enable compose.gpu.yaml
docker compose up -d
```

Open <http://127.0.0.1:8765> and follow the setup wizard. Running inside WSL, on macOS, or natively?
See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). Something not connecting? Run `docker compose exec app wardlight doctor`.

## Documentation

| Document | Contents |
|---|---|
| [`docs/SPEC.md`](docs/SPEC.md) | Product specification and milestones |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Docker, runtime modes, GPU, connectivity |
| [`docs/RIOT_POLICY.md`](docs/RIOT_POLICY.md) | What the app may and may not do |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Design system and layouts |
| [`docs/DEPENDENCIES.md`](docs/DEPENDENCIES.md) | Verified dependency versions |

## Contributing

Contributions are welcome once the foundation milestone lands. See `CONTRIBUTING.md`.

## License

To be defined (MIT or Apache-2.0).

## Legal

Wardlight isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone
officially involved in producing or managing Riot Games properties. Riot Games, and all associated
properties are trademarks or registered trademarks of Riot Games, Inc.
