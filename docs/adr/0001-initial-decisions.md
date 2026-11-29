# ADR 0001: Initial decisions

- Date: 2026-11-29
- Status: accepted; decision 3 (Docker as the default runtime) superseded by ADR 0002

## Context

Wardlight is an open-source, self-hosted coaching app that any League of Legends player can run. The game
runs on Windows or macOS; many developers and users run Docker from WSL. The UI may sit on any screen.

## Decisions

1. **Official data sources only.** Live Client Data API in game, Riot API for history, Data Dragon for
   static data, the LCU only for client phase and champion select. Reason: Riot policy and the game-memory
   block in force since October 2026.
2. **Generic product.** No account, role or region baked in; multiple Riot accounts supported; every user
   brings their own Riot key. English everywhere, i18n-ready.
3. **Docker Compose as the default runtime** (`app` + `ollama`), with overrides for NVIDIA GPU and host
   networking, plus a native mode. Reason: one way to install for everyone; native mode covers setups where
   containers cannot reach the game.
4. **Web UI served locally, installable as a PWA**, responsive down to a compact mode. Reason: works on any
   monitor setup and from inside Docker; no overlay.
5. **Python backend, React + TypeScript frontend.** Python for data work, SQLite and LLM SDKs; React for
   tabs, cards and live charts.
6. **LLM chosen per feature** (pre-game, live, post-game, weekly) among local (Ollama or OpenAI-compatible)
   and Claude Haiku, Sonnet or Opus, with per-call cost tracking and a monthly budget. The app installs
   and manages local models itself.
7. **Live read is event-driven** with a minimum interval and a per-game cap, always phrased as options.
   Reason: cost, player attention and Riot policy.
8. **Post-game before live in the milestone order.** Reason: highest value, no policy risk.

## Consequences

- Users need a Riot API key; Claude models need a Claude Console key with credit.
- No map positions during a match: live advice cannot depend on where the player is.
- Reaching the game's loopback APIs from containers depends on the host setup; the doctor must detect and
  explain it.
