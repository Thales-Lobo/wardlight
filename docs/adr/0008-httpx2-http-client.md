# ADR 0008: httpx2 as the HTTP client, mocked with its MockTransport

- Date: 2026-11-29
- Status: accepted

## Context

The kickoff plan used `httpx` 0.x with `respx` for mocks. While building the backend skeleton
(2026-11-29) we found that the ecosystem has moved:

- `httpx` has seen little activity; Pydantic now maintains its continuation as **`httpx2`**
  (2.16.2, BSD-3-Clause, <https://github.com/pydantic/httpx2>), with the same API.
- The official `anthropic` SDK (2.14.0) depends on `httpx2>=2,<3`.
- Starlette 1.10 (FastAPI's `TestClient`) prefers `httpx2` and emits a deprecation warning with
  `httpx`, which our `filterwarnings = error` turns into a failure.
- `respx` supports only `httpx`; its `httpx2` port (`respx2`) is an alpha.

## Decision

- Use **`httpx2`** for every outbound HTTP call (Riot API, Live Client, LCU, Data Dragon, Ollama,
  OpenAI-compatible servers) and in development tools. No direct dependency on `httpx`.
- Outbound adapters receive their `httpx2.AsyncClient` (or a transport) through the constructor.
  Tests inject a client backed by **`httpx2.MockTransport`** with a handler that records requests and
  returns recorded payloads. No mocking library.
- import-linter forbids both `httpx` and `httpx2` in `domain` and `application`.

## Consequences

- One HTTP stack in the dependency tree, shared with the Anthropic SDK.
- Tests are explicit about the requests they expect (handlers see the real `httpx2.Request`).
- `httpx2` uses `truststore` for system certificates by default; adapters for the game APIs still
  pass an explicit `ssl.SSLContext` built from `certs/riotgames.pem`.
