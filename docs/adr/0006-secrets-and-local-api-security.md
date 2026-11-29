# ADR 0006: Secret storage and local API security

- Date: 2026-11-29
- Status: accepted

## Context

The app holds a Riot API key and optionally an Anthropic key. It serves an HTTP API on the player's
machine, where other local processes and any website open in a browser could try to call it.

## Decision

- **Secret store port** with backends chosen at startup:
  1. environment variables and Docker secrets (`/run/secrets/*`), read-only, highest precedence;
  2. **Windows Credential Manager via keyring** in the desktop app (macOS Keychain later);
  3. a `0600` JSON file in the data volume in Docker mode.
- The API never returns secret values (only `configured` and a masked hint), logs pass through a
  redaction processor, and LLM context builders never receive secrets.
- **Desktop:** the shell generates a 256-bit token per launch and writes it to the sidecar's stdin;
  the sidecar binds a random free port on `127.0.0.1` and announces it on stdout. Every `/api` request
  needs `Authorization: Bearer <token>`. Only the webview receives the token, through a Tauri command.
  CORS allows only the Tauri origins. Passing the token on stdin (not argv or env) keeps it out of
  process listings.
- **Docker/browser:** bind `127.0.0.1`; `Host` header allow-list against DNS rebinding; `Origin`
  check on state-changing requests; no CORS. LAN mode requires a token.
- **Developer workflow:** Claude Code is denied reading `.env` and secrets files
  (`.claude/settings.json`); when a key is needed, `.env` is created from `.env.example` and the
  maintainer pastes the value.

## Consequences

- Secrets survive reinstalls on desktop (Credential Manager), and "delete app data" does not remove
  them; the uninstall and "delete data" flows also clear Wardlight's credential entries.
- SSE uses `fetch` streaming instead of `EventSource` so it can send the header.
