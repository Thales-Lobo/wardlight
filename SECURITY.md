# Security policy

## Supported versions

Wardlight is pre-alpha. Only the latest release (and `main`) receives security fixes.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's private vulnerability reporting:
<https://github.com/Thales-Lobo/wardlight/security/advisories/new>. Include what you found, how to
reproduce it, and the impact you expect. You will get an answer within a few days; there is no bug
bounty.

Never include real API keys, Riot IDs or other personal data in a report: use placeholders.

## Scope

The threat model, trust boundaries and mitigations are in
[`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md).

Especially relevant:

- leaks of API keys or other secrets (logs, API responses, crash reports, LLM prompts, files);
- the local API: anything that lets another local process, a website or a LAN client call it without
  the token, or bypass the `Host`/`Origin` checks;
- the desktop app: sidecar handshake, updater, installer;
- anything that could make Wardlight break Riot's policies (memory access, automation, information
  the player should not have).

Out of scope: vulnerabilities in the game client or Riot's services (report those to Riot), and
issues that need an already compromised machine.
