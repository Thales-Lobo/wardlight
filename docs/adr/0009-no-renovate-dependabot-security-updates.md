# ADR 0009: No Renovate; Dependabot security updates and a dependency pass per milestone

- Date: 2026-11-29
- Status: accepted (supersedes decision 3 of [ADR 0004](0004-repository-automation-and-license.md))

## Context

ADR 0004 chose Renovate for automated dependency update PRs. The maintainer decided against it:
Wardlight is a personal project, and a stream of version-bump PRs costs review time and CI minutes
without making the app better. Versions should stay pinned and stable, and change only when there is
a reason.

## Decision

- **No Renovate.** `renovate.json` is removed and the app is uninstalled from the repository.
- **Pinned versions:** lock files (`uv.lock`, `pnpm-lock.yaml`, `desktop/Cargo.lock`), exact versions
  in `web/package.json`, GitHub Actions by commit SHA, container images by tag and digest.
- **Security updates only, automatically:** Dependabot security alerts and Dependabot security
  updates are enabled. `.github/dependabot.yml` lists every ecosystem (uv, npm/pnpm, cargo, GitHub
  Actions, Docker, Compose) with `open-pull-requests-limit: 0`, which turns version updates off while
  security updates keep working and get our labels and Conventional Commit prefix.
- **One deliberate update pass per milestone:** at the end of each milestone, one PR updates
  dependencies to their latest stable releases (checked against the official registries), refreshes
  `docs/DEPENDENCIES.md`, and merges with CI green. Major upgrades that need code changes get their
  own issue.

## Consequences

- Fewer PRs; known vulnerabilities still produce a PR within hours of an advisory.
- Between passes, dependencies may lag behind by up to one milestone. `uv run poe audit` and the
  Dependabot alerts cover what matters in the meantime.
- OpenSSF Scorecard's "Dependency-Update-Tool" check is satisfied by `dependabot.yml`.
