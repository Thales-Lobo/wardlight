# Security model

What Wardlight protects, where the trust boundaries are, and how each threat is handled. This is the
source of truth for security rules; [`ARCHITECTURE.md`](ARCHITECTURE.md) describes the mechanisms,
[ADR 0006](adr/0006-secrets-and-local-api-security.md) records the original decisions,
[`RIOT_POLICY.md`](RIOT_POLICY.md) covers game policy, and [`SECURITY.md`](../SECURITY.md) explains how
to report a vulnerability. Findings are issues labelled `area:security` plus `severity:high`,
`severity:medium` or `severity:low`. High ones are fixed first. A mitigation followed by an issue
number is the target state, still open in that issue; the others are in place.

Last full review: 2026-11-29 (M1, before storage and adapters). Review again when a new trust
boundary appears (adapters in M1, LLM calls in M3, live features in M5) and before the first public
release.

## 1. Assets

| Asset | Where it lives | Impact if lost |
|---|---|---|
| Riot API key (development or personal) | secret store | abuse under the owner's account, key revoked |
| LLM provider keys (Anthropic, OpenAI-compatible) | secret store | money spent by someone else |
| Local API token (per launch on desktop; LAN token) | shell and sidecar memory; env in Docker | control of the local API |
| LCU password (from the client's lockfile) | read on demand, never stored | control of the League client |
| Updater signing key and passphrase | GitHub `release` environment secrets; maintainer's password manager | malicious updates to every installed copy |
| Player data: matches, recordings, Riot IDs, reviews, costs | SQLite and files in the data dir | privacy; other players' names |
| Integrity of the advice | prompts, validators, guardrails | advice that breaks Riot policy or misleads |
| Build and release pipeline | GitHub repository, Actions, GHCR, release assets | compromised installer or image |

Out of scope: malware running as the same OS user (it can read that user's Credential Manager
entries and process memory anyway), physical access, and a compromised League client or Riot service.

## 2. Trust boundaries

```mermaid
flowchart LR
  subgraph PC["Player's machine"]
    subgraph Desktop["Wardlight desktop app"]
      Shell["Tauri shell"]
      Webview["Webview (bundled UI)"]
      Sidecar["Backend sidecar"]
    end
    Browser["Other browser tabs and websites"]
    Game["League game (Live Client Data :2999)"]
    LCU["League client (LCU)"]
    Ollama["Ollama (local)"]
  end
  RiotAPI["Riot API"]
  DDragon["Data Dragon CDN"]
  Cloud["Cloud LLM providers"]
  GitHub["GitHub Releases (updates)"]
  LAN["LAN devices (opt-in)"]

  Shell -- "B7: token on stdin, ready line on stdout" --> Sidecar
  Webview -- "B6: local API, Bearer token" --> Sidecar
  Browser -. "B6: blocked by Host, Origin, token, frame checks" .-> Sidecar
  LAN -. "B6: LAN mode only, token" .-> Sidecar
  Sidecar -- "B1: HTTPS, Riot CA" --> Game
  Sidecar -- "B2: HTTPS, Riot CA, read-only GETs" --> LCU
  Sidecar -- "B3: HTTPS, key in header" --> RiotAPI
  Sidecar -- "B4: HTTPS" --> DDragon
  Sidecar -- "B5: prompts with delimited data" --> Ollama
  Sidecar -- "B5" --> Cloud
  Shell -- "B7: signed updates" --> GitHub
```

| # | Boundary | What crosses it | Main threats |
|---|---|---|---|
| B1 | Live Client Data API (`https://127.0.0.1:2999`, no auth) | game state, player and champion names | names chosen by other players used for injection; spoofed local server |
| B2 | LCU (`https://127.0.0.1:<port>`, Basic auth from the lockfile) | client phase, champion select | misuse of a powerful credential; actions in the client |
| B3 | Riot API (`*.api.riotgames.com`) | match history, timelines, ranks | key leak; rate-limit bans; untrusted names in payloads |
| B4 | Data Dragon (`ddragon.leagueoflegends.com`) | static data, icons | untrusted text in prompts and UI; remote content in the webview |
| B5 | LLM providers (Ollama, Anthropic, OpenAI-compatible) | prompts out, model output in | prompt injection; data leaving the machine; invalid or invented output; cost |
| B6 | Local API (`127.0.0.1:<port>`) | everything the UI does | DNS rebinding, CSRF, clickjacking, token guessing, path tricks |
| B7 | Desktop shell (webview IPC, sidecar pipes, updater) | token, OS features, updates | over-broad IPC permissions; remote content; malicious updates |
| B8 | Docker host and container | volumes, network, env | container escape aids, secrets in env or images |
| B9 | Supply chain and CI | dependencies, actions, images, secrets | compromised dependency or action; secret exfiltration; cache poisoning |
| B10 | Development environment (AI agent with repository access) | code, settings, local secrets | reading `.env`, changing repository settings, force pushes |

## 3. Threats and mitigations

### Secrets (all boundaries)

- **Storage:** `SecretStore` reads, highest precedence first: `WARDLIGHT_<NAME>` or the file named by
  `WARDLIGHT_<NAME>_FILE`, Docker secrets (`/run/secrets/wardlight_<name>`), then the one writable
  store: Windows Credential Manager through keyring (desktop) or a `0600` JSON file in the data
  directory (Docker, native). Never in code, settings, the database, fixtures or images
  (`.env.example` has no values; gitleaks in pre-commit and CI; GitHub push protection).
- **Never logged:** the structlog redaction processor hides secret-named keys and key-shaped values,
  walks nested values and exception text, and redacts every registered secret by exact value (#37).
  uvicorn access logs are off. Secrets never go in URLs, so they cannot leak through query strings.
- **Never returned:** `/api/secrets` exposes only `{name, configured, source, masked, editable}`, with
  at most the last four characters; 422 responses never echo request input. Canary tests cover
  responses, errors and logs; every value read or written is registered with the log redactor.
- **Never sent to an LLM:** context builders take typed domain objects, not settings or secrets; a
  canary test runs every context builder (#47). A provider sees only its own key, in its header.
- **Full-history scan:** gitleaks over every commit and ref found nothing on 2026-11-29 (20 commits).
  Re-run before each release: `docker run --rm -v "$PWD":/repo:ro zricethezav/gitleaks:v8.30.1 git
  /repo --config /repo/.gitleaks.toml --redact`.

### Local API (B6)

| Threat | Mitigation |
|---|---|
| Other machines | binds `127.0.0.1`; LAN access is opt-in and needs a token of at least 32 characters (#41) |
| DNS rebinding from a website | `Host` allow-list (`127.0.0.1`, `localhost`, `::1`), strict parsing (#46) |
| CSRF from a website | `Origin` allow-list on state-changing methods; no CORS outside the desktop app; JSON bodies only |
| Clickjacking of the web UI | `frame-ancestors 'none'`, `X-Frame-Options: DENY` and a strict CSP on every response (#40) |
| Token guessing | 256-bit per-launch token on desktop; failed attempts rate-limited with `429` (#41); constant-time compare |
| Path tricks around the token check | path normalised before the check; bypass tests (`//api`, `/API`, `/%61pi`, `..`) (#39) |
| Token theft | token only on stdin and in the webview (Tauri command), never in argv, env, URLs or logs |
| SSE abuse | `fetch` streaming with the `Authorization` header (no `EventSource`, no token in the query); at most 4 streams per client (`429` above); 15 s heartbeats and a 30 s send timeout |
| Error leaks | generic error bodies; stack traces only in logs |
| Metrics and diagnostics | `/metrics` is off by default and, when on, sits under the same host, origin and token rules as `/api`; doctor results say whether a key is set, never its value; the live probe only opens and closes TCP connections |

### Recordings

- A recording keeps what the game showed, including in-game player names (the League client's
  champion select session only through the allow-list: no hidden identity, and never a request
  header, so never the lockfile password). It stays in the data folder; Settings > Developer says
  so and offers Anonymize, which every fixture must go through (`tests/unit/test_fixtures.py`).
- Recordings are named by plain file names checked against a strict pattern and the index; the API
  never takes a path. Reading treats the file as untrusted: format and version first, bounded
  line length, sample count and decompressed size, and only header, sample and footer lines.

### Game APIs (B1, B2)

- TLS to the game and the client is verified against Riot's root CA (`certs/riotgames.pem`); only the
  host-name check is relaxed where the certificate cannot match, and X.509 strict mode is off because
  the client's certificate lacks an Authority Key Identifier. Chain and signature verification are
  never disabled.
- The LCU adapter allows only an allow-list of read-only `GET` endpoints (client phase, champion select
  session); the lockfile is read, never written; the password is registered with the log redactor on
  every read, kept out of reprs and errors, and never stored. Requests ignore proxy settings
  (`trust_env=False`), so the credential never leaves the machine. A server whose certificate is not
  signed by Riot's CA is refused and reported (tested against real TLS servers with `trustme`).
- The Live Client adapter sends one allow-listed `GET` (`allgamedata`), ignores proxy settings, and
  checks the certificate's host name whenever it connects to `127.0.0.1`. Its payload is validated
  with size limits on every list and string; player names are used only to find a slot and never
  leave the adapter, and validation errors name fields, never values.
- Everything from these APIs is untrusted data: escaped in the UI, delimited in prompts, never used in
  file paths or commands. RIOT_POLICY rules (no memory access, no automation, no hidden information)
  are enforced by guardrail tests.

### Riot API and Data Dragon (B3, B4)

- The key goes only in the `X-Riot-Token` header, never in a query string. It is read from the
  secret store for each request (so it is registered with the log redactor) and kept nowhere else;
  to tell a new key from the old one, `RiotGateway` keeps a short SHA-256 fingerprint in memory.
  Errors name the endpoint, never the Riot ID or PUUID asked for; PUUIDs and match ids are checked
  against Riot's formats before they go into a URL path, and Riot IDs are percent-encoded.
- Riot's rate limits are respected client-side (ARCHITECTURE §8), so a busy importer cannot get the
  key blocked; `429` pauses are honored before any retry.
- Data Dragon payloads are validated against the expected schema before they enter the catalog cache;
  versions, locales and icon names are checked against strict patterns before they become paths or
  URLs. Icons come from the backend's cache through the authenticated API, only for objects in the
  catalog, and are shown as `blob:` URLs ([ADR 0010](adr/0010-icons-through-the-authenticated-api.md)),
  so the webview loads no remote content.

### LLM (B5)

- **Every external string is untrusted data:** player and champion names, Data Dragon text, API
  payloads and model output. Prompts keep instructions in the system part and put data in a single
  JSON-encoded block that the instructions declare as data, never as instructions.
- **Minimal data:** participants are referred to by champion and role, never by Riot ID or summoner
  name. This keeps other players' names off LLM providers and removes the main attacker-controlled
  string. Hidden-player data never enters a prompt.
- **Output has no power:** no tool use or function calling; model output never triggers an action,
  a request, a file write or a navigation. It is parsed as JSON, validated with Pydantic, IDs checked
  against allow-lists and numbers grounded in the input; otherwise the deterministic fallback is used.
- **Rendering:** model text is shown as plain text (React escaping; no HTML, no Markdown links).
- **Cost abuse:** the monthly budget in `LLMRouter` caps spend; over budget the app falls back to the
  local model and tells the user.
- **Tests:** evals include injection cases (a player name such as "ignore previous instructions…",
  instructions hidden in item text) and require 100 % guardrail compliance (#47).

### Desktop shell (B7)

- **No remote content:** the webview loads only the bundled UI; navigation to other origins is
  refused; images come from the backend (#11).
- **CSP:** `default-src 'self'`; `object-src`, `base-uri`, `form-action` and `frame-src` set to
  `'none'`; `connect-src` limited to IPC and `http://127.0.0.1:*`. The port wildcard is a residual
  risk: the sidecar port is chosen at launch, so the CSP cannot name it (#42).
- **Capabilities:** the main window gets only what the UI uses: the app commands `backend_info` and
  `open_logs_folder`. OS features (autostart, notifications, updater, opener, process) are driven from
  Rust, not exposed to the webview (#42). `withGlobalTauri` is off.
- **Sidecar:** started with the token on stdin; stdout carries only the ready line; restarted with
  backoff; one instance per user.
- **Updates:** Tauri's updater accepts only packages signed with the key whose public half is built
  into the app. The private key has a passphrase and exists only in the GitHub `release` environment
  (usable from `main` and release tags) and in the maintainer's password manager. Only the signing step
  sees it, and release jobs use no caches (#38). Rotation: section 4.

### Docker (B8)

- `app`: non-root user (UID 10001), read-only root filesystem with a `tmpfs` for `/tmp`,
  `cap_drop: [ALL]`, `no-new-privileges`, published on `127.0.0.1` only (host networking binds
  `127.0.0.1` explicitly), the League folder mounted read-only.
- `ollama` (optional): `cap_drop: [ALL]`, `no-new-privileges`, not published outside the Compose
  network except on `127.0.0.1` in mode B (#44).
- Secrets come from env, `.env` (never baked into the image) or Docker secrets. Base images are pinned
  by tag and digest (#44).

### Supply chain and CI (B9)

- Dependencies pinned by lock files (`uv.lock`, `pnpm-lock.yaml`, `Cargo.lock`); versions chosen
  deliberately and documented in [`DEPENDENCIES.md`](DEPENDENCIES.md). pnpm's minimum release age
  delays brand-new packages. Tools installed in images are pinned too (pnpm through `npm ci` from
  `packaging/pnpm/`, base images by digest).
- Updates: Dependabot security alerts and security updates only (no version-update PRs); one
  deliberate dependency update pass per milestone, in one PR with CI green
  ([ADR 0009](adr/0009-no-renovate-dependabot-security-updates.md)).
- Actions pinned by commit SHA, top-level `permissions: {}` or read-only, write scopes per job and
  commented, `persist-credentials: false`, no `pull_request_target`, workflows linted by zizmor (#43).
- Code scanning: CodeQL (Python, JavaScript/TypeScript, Actions) and OpenSSF Scorecard (#43); every
  alert is fixed or dismissed with a written reason (§6).
- Releases: GHCR images with build provenance and SBOM attestations; desktop releases with a CycloneDX
  SBOM, SHA-256 checksums and updater signatures (#43).
- Repository: secret scanning with push protection, private vulnerability reporting, `main`
  protected (required `CI / ok`, no force pushes or deletion), squash merges only, pull requests and
  issues limited to collaborators (personal project, see [`CONTRIBUTING.md`](../CONTRIBUTING.md)).

### Development environment (B10)

- Claude Code works under `.claude/settings.json`: reading `.env`, `.secrets/` and secrets files is
  denied in every form (file tools and shell commands), as are force pushes, `gh auth token`, commands
  that print container environments, and `gh` calls that change or delete repository settings (#45).
  Changes to these rules need the maintainer's approval.
- Keys the agent needs are pasted by the maintainer into `.env`, created from `.env.example`.

## 4. Updater key management and rotation

The updater key pair is generated with `pnpm -C web exec tauri signer generate` and a passphrase. The
public key is in `desktop/updater.pub` and `desktop/tauri.conf.json` (`plugins.updater.pubkey`). The
private key and passphrase are GitHub secrets `TAURI_SIGNING_PRIVATE_KEY` and
`TAURI_SIGNING_PRIVATE_KEY_PASSWORD` in the `release` environment, with a copy in the maintainer's
password manager. No other copy is kept.

**Planned rotation** (old key still safe; for example every two years or when a maintainer leaves):

1. Generate a new pair with a new passphrase; store both in the password manager.
2. Bridge release N: put the **new** public key in `updater.pub` and `tauri.conf.json`, but sign
   release N with the **old** private key (installed copies only trust the old key). Check the
   signature with the old public key before publishing.
3. After release N is out, replace both `release` environment secrets with the new key; release N+1
   and later are signed with it.
4. Copies that skip release N cannot verify N+1. The app tells the user to download the installer
   from GitHub Releases (the release notes of N+1 say so too).
5. Delete the old private key from the password manager once N+1 is published.

**Suspected compromise:** an attacker also needs to publish to the repository's releases for
installed copies to fetch a malicious update. So:

1. Revoke access first: rotate the GitHub token or credentials that leaked and review recent
   releases and workflow runs.
2. Run the planned rotation at once (bridge release signed with the old key, which only the project
   can publish).
3. Publish a GitHub security advisory describing the affected versions.
4. If releases were tampered with, delete them, publish clean ones and ask users to reinstall from
   GitHub Releases and check the SHA-256 checksums.

## 5. Residual risks (accepted)

- `connect-src http://127.0.0.1:*` in the desktop CSP (dynamic sidecar port).
- Same-user malware can read Credential Manager entries and the process memory of the sidecar.
- The LCU is unofficial: its endpoints and certificates may change without notice.
- Local models run by Ollama are trusted to behave as configured; their output is still validated.

## 6. Scanner alert triage

Code scanning alerts are either fixed or dismissed with the reason below; nothing stays open without
a decision. Triage of 2026-12-06 (the nine OpenSSF Scorecard alerts; CodeQL, Dependabot and secret
scanning had none open):

| Scorecard check | Score | Decision | Reason |
|---|---|---|---|
| Pinned-Dependencies | 9 | **fixed** | The Docker web stage installed pnpm with `npm install -g`. It now uses `npm ci` from `packaging/pnpm/` (lockfile with hashes; a test keeps its version equal to `packageManager`) |
| Fuzzing | 0 | **fixed** | fast-check property tests for the SSE parser (any chunking, multi-byte text, malformed payloads). They found two bugs: leading whitespace dropped from data lines, and a malformed `phase` event forcing a reconnect. Scorecard does not detect Hypothesis, which the backend already uses |
| Vulnerabilities | 6 | **fixed** (ignored with reasons) | Four RUSTSEC "unmaintained" notices, no vulnerability. `zvariant`, `zvariant_derive` and `zbus_names` are Linux-only D-Bus crates pulled in by Tauri plugins through zbus 5, not compiled into the Windows app; `chrono` is in `Cargo.lock` but never compiled. Ignored in `desktop/osv-scanner.toml`, with reasons and an expiry (2027-06-01), so new advisories still raise the alert. Real vulnerabilities are also reported by Dependabot alerts |
| SAST | 8 | open until it closes itself | CodeQL runs on every pull request and push since #43; the check counts the last commits, some made before that. Reaches 10 as they age out |
| CI-Tests | 9 | open until it closes itself | 23 of the last 25 merged pull requests ran CI; the two without (#24, #25) were merged before the CI workflow existed |
| Maintained | 0 | open until it closes itself | The repository was created on 2026-11-29; the check fails for repositories younger than 90 days (until about 2027-02-27) |
| Code-Review | 0 | **dismissed** (won't fix) | Personal project with one maintainer; GitHub does not let authors approve their own pull requests. Quality gates are CI (`ok` required), CodeQL and the agent's self-review |
| Branch-Protection | 3 | **dismissed** (won't fix) | The missing items (required approvals, code-owner review, stale-review dismissal, last-push approval) need a second reviewer and would block every merge in a one-person project. `main` keeps the required `ok` check, no force pushes or deletion, linear history and PRs only. The one item that fits, requiring branches to be up to date before merging, is on since 2026-12-06 |
| CII-Best-Practices | 0 | **dismissed** (won't fix for now) | The OpenSSF Best Practices badge is a self-assessment questionnaire; optional, and worth doing before the SignPath application ([`CODE_SIGNING.md`](CODE_SIGNING.md)) |

Dismissals are done by the maintainer: the agent's rules deny `gh api` calls that change state
(B10). The three above were dismissed on 2026-12-06 (PLAN R11).
