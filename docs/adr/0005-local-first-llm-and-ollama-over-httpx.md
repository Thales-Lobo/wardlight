# ADR 0005: Local-first LLM, Ollama over plain httpx

- Date: 2026-11-29
- Status: accepted

## Context

The maintainer wants a free setup first: only the local provider until a Claude key is added. Users
choose a model per feature. Ollama runs as Ollama for Windows (desktop), as a Compose service (Docker)
or anywhere reachable.

## Decision

- Without a Claude key every feature uses the local model; Claude defaults (Haiku for pre-game and
  live, Sonnet for post-game and weekly) apply only once a key exists. The Anthropic provider is built
  fully and tested with mocks.
- Per-feature model switching exists from M3 day one, through `LLMRouter`.
- **Ollama is called with plain HTTP (httpx2)**, not the `ollama` Python package. We need five endpoints
  (`/api/chat` with a JSON schema in `format`, `/api/tags`, `/api/pull` streaming progress,
  `/api/delete`, `/api/ps`); the HTTP client (httpx2 since ADR 0008) is already a dependency with
  timeouts, retries and transport-level mocking
  shared with the other adapters, and the official client adds its own exception and model types we
  would have to translate anyway.
- The default local model per hardware tier is chosen by the eval suite (JSON validity, guardrails,
  grounding, latency) and recorded in a later ADR.

## Consequences

- We follow Ollama API changes ourselves; contract tests on recorded responses catch breakage.
- `config/local-models.yaml` lists verified tags per memory tier.
