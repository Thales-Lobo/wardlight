# Contributing to Wardlight

Thanks for helping. Wardlight is a public project for every League of Legends player, so two things
matter more than anything else: **Riot's policies** and **nobody's personal data**.

## Before you start

- Read [`docs/PLAN.md`](docs/PLAN.md) (status), [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) (how
  the code is organized) and, for anything that runs during a match,
  [`docs/RIOT_POLICY.md`](docs/RIOT_POLICY.md).
- Pick an open issue or open one first for anything non-trivial, so we agree on the approach.

## Ground rules

- **Riot policy:** official APIs only; no game memory, no automation, no information the player would
  not have, no enemy timers; live advice is always 2–3 options, never orders. In-match features ship
  with guardrail tests.
- **No personal data:** no Riot IDs, API keys, real player names or unanonymized recordings anywhere —
  code, docs, fixtures, screenshots, issues or commit messages. Use the anonymizer for recordings.
- **No secrets:** keys live in env vars, Docker secrets or the OS credential store. gitleaks runs in
  pre-commit and CI; GitHub push protection is on.
- **The LLM never invents game data:** items, champions and numbers come from Data Dragon, the APIs or
  the database, and outputs are validated.

## Development setup

Requirements: Python 3.14 with [uv](https://docs.astral.sh/uv/), Node 26 LTS with
[pnpm](https://pnpm.io/) 12, and (for the desktop shell) Rust via rustup. Docker is optional.

```bash
uv sync                       # backend + dev tools
uv run pre-commit install     # git hooks (secrets, format, commit messages)
pnpm -C web install           # frontend
uv run poe check              # everything CI runs: lint, types, boundaries, tests, frontend checks
```

The exact commands for each task are in [`CLAUDE.md`](CLAUDE.md#commands) and `pyproject.toml`
(poethepoet tasks). Tests never need the network or the game: they use anonymized recordings in
`tests/fixtures/`.

## Workflow

1. One branch per issue: `feat/…`, `fix/…`, `docs/…`, `chore/…`.
2. [Conventional Commits](https://www.conventionalcommits.org/) (`feat(live): …`, `fix: …`), small and
   atomic, with a body that explains why. The commit-msg hook checks the format.
3. Open a PR to `main` using the template: summary, test notes, checklist, linked issue.
4. CI must be green (`CI / ok`). PRs are squash-merged, so the PR title becomes the commit message.
5. Update the docs your change affects in the same PR (commands, structure, env vars, behavior).
6. Non-trivial decisions (libraries, data formats, approach changes) get an ADR in `docs/adr/`.
7. Prompt changes bump the prompt version, run the evals, and include the summary in the PR.

## Code style

Typed everywhere (mypy strict for `domain` and `application`, TypeScript strict), small modules and
short functions, clear names, docstrings on public interfaces, no dead code, no TODO without an issue
link. Business logic lives only in `domain/` and `application/`. Formatting is automatic (ruff,
prettier, rustfmt).

## Licensing

By contributing you agree that your contributions are licensed under the
[Apache License 2.0](LICENSE).
