# ADR 0004: Repository automation, CI gate and license

- Date: 2026-11-29
- Status: accepted

## Decisions

1. **License: Apache-2.0** (explicit patent grant and contribution terms without a CLA).
2. **Releases: release-please** (`googleapis/release-please-action`). It reads Conventional Commits on
   `main`, keeps a release PR with the changelog and the next semver version, and tags on merge. The
   release workflow then publishes the GHCR image (amd64 + arm64) and the Windows installer with the
   updater manifest. Chosen over semantic-release because it needs no Node release toolchain, keeps
   releases reviewable as a PR, and handles multiple version files (`pyproject.toml`,
   `web/package.json`, `desktop/tauri.conf.json`, `desktop/Cargo.toml`) with its generic updaters.
3. *(Superseded by [ADR 0009](0009-no-renovate-dependabot-security-updates.md): no Renovate.)*
   **Dependency updates: Renovate** (GitHub app). It covers uv, pnpm, cargo, Dockerfile and Compose
   digests, GitHub Actions SHAs and pre-commit revs in one tool, with grouping. Dependabot alerts stay
   on for vulnerability notices.
4. **CI gate:** one workflow with jobs per area (backend, frontend, docs, Docker, desktop) and a final
   `ok` job that depends on all of them and fails if any failed. Only `CI / ok` is a required check, so
   path-filtered or skipped jobs never block merges and adding a job never needs a ruleset change.
5. **Supply chain:** every action pinned to a full commit SHA; lockfiles committed and used frozen in
   CI; gitleaks in pre-commit and CI; GitHub secret scanning with push protection.
6. **`main` protection:** ruleset with required `CI / ok`, squash merge only, linear history, no force
   push or deletion, 0 required approvals (single maintainer; the agent merges its own PRs once CI is
   green).

## Implementation notes (2026-11-29)

- release-please runs with `GITHUB_TOKEN` ("Allow GitHub Actions to create pull requests" is on). PRs
  opened with `GITHUB_TOKEN` do not trigger workflows, so the release workflow dispatches `ci.yml` on
  the release branch (`workflow_dispatch` is allowed with `GITHUB_TOKEN`); the resulting `ok` check
  satisfies the ruleset. No personal access token is needed.
- Versions bumped by release-please: `pyproject.toml`, `uv.lock` (project entry) and
  `web/package.json`; the desktop files join when the shell exists (M1).
- Renovate waits 3 days after a release (`minimumReleaseAge`), above pnpm's own 1-day policy.

## Consequences

- Conventional Commit titles are mandatory (squash merge uses the PR title); a commit-msg hook checks them.
- The maintainer installs the Renovate app once on the repository.
