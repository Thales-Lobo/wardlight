# Code signing (Windows installer)

Status (2026-11-29): **not applied yet.** The installer is unsigned, so SmartScreen warns on first
launch (README and [`DEPLOYMENT.md`](DEPLOYMENT.md) §1 explain it). The maintainer approved applying
for free signing for open-source projects; nothing paid. This file holds the eligibility check, the
work left before applying, and a draft of the application. It is separate from the updater signature,
which Wardlight already has ([`SECURITY_MODEL.md`](SECURITY_MODEL.md) §4).

## Option: SignPath Foundation

[SignPath Foundation](https://signpath.org/) issues a code signing certificate in its own name and lets
eligible open-source projects sign through [SignPath.io](https://signpath.io) for free. The certificate
shows "SignPath Foundation" as the publisher. Paid alternatives (Azure Trusted Signing, commercial or
"open source" certificates from CAs) are out of scope.

### Eligibility against the published conditions

Checked against <https://signpath.org/terms> on 2026-11-29. The application form itself could not be
read automatically, so its exact fields are to be confirmed when applying.

| Condition (summary) | Wardlight | Status |
|---|---|---|
| OSI-approved license for all components, no commercial dual licensing | Apache-2.0; dependencies are open source (release SBOM lists them) | ok |
| No proprietary components (system libraries allowed) | WebView2 is installed by Microsoft's bootstrapper, not bundled; PyInstaller bundles CPython (PSF license) and open-source wheels | ok, confirm with the first SBOM |
| No malware or potentially unwanted programs | none | ok |
| Actively maintained | yes | ok |
| **Already released in the form to be signed** | no release yet | **blocker until the first release** (end of M1) |
| Functionality described on the download page | README and release notes | ok |
| **Verifiable reputation** ("we cannot sign binaries based on source code that nobody knows") | new personal project | **risk**: apply after a few releases; acceptance is at SignPath's discretion |
| Team roles: authors, reviewers, approvers; every signing request approved by a trusted member | one maintainer holds all roles; no external pull requests exist to review | **risk**: ask whether a single-maintainer project is accepted |
| MFA for every team member on SignPath and GitHub | maintainer to confirm GitHub MFA | to do |
| Code signing policy page, linked from the README and download pages | draft below | publish after approval |
| Privacy: no data sent to systems the user did not choose unless disclosed, shown at install and with an opt-out | update checks to GitHub Releases are automatic | **to do** (#61) |
| Signed binaries carry metadata (product name = project name, product version) | Tauri sets it on `wardlight.exe` and the installer; the PyInstaller sidecar has none yet | **to do** (#61) |
| Binaries built from source in a verifiable way (origin verification) | GitHub Actions release workflow from a tag | ok; add SignPath's GitHub integration after approval |
| No features to find or exploit security weaknesses | none | ok |
| Every release approved manually for signing | fits the release flow (the maintainer merges the release PR, then approves the signing request) | ok |

Upstream binaries inside the package (CPython, Python wheels with native code) may stay unsigned and
must not be signed with Wardlight's subscription.

## Before applying

1. First public release with the NSIS installer (end of M1; the updater key is in place, R8 done).
2. #61: privacy notice (`PRIVACY.md`, shown by the installer and in Settings) and an "automatically check
   for updates" setting; version metadata on `wardlight-server.exe`.
3. Maintainer: MFA on GitHub (done; an authenticator app is better than SMS) and later on SignPath.
4. A few releases in use, so the project has some public history.
5. Optional, helps the "reputation" condition: the OpenSSF Best Practices badge (passing level), a
   self-assessment at <https://www.bestpractices.dev> that also clears a Scorecard check
   ([`SECURITY_MODEL.md`](SECURITY_MODEL.md) §6).

## Draft application (for the maintainer to submit at <https://signpath.org/apply>)

- **Project name:** Wardlight
- **Repository:** <https://github.com/Thales-Lobo/wardlight>
- **Homepage / download page:** the repository README and its GitHub Releases
- **License:** Apache-2.0
- **Description:** Self-hosted, open-source coach for League of Legends. A Windows desktop app (Tauri shell
  with a bundled Python backend) that reads only Riot's official APIs and shows a pre-game plan, a live
  read of the match as options, and a post-game review. It never modifies the game or the client.
- **What to sign:** the NSIS installer (`Wardlight_<version>_x64-setup.exe`), `wardlight.exe` (Tauri
  shell) and `wardlight-server.exe` (PyInstaller sidecar), built by GitHub Actions from release tags.
- **Build system:** GitHub Actions on `windows-latest`, workflow `release.yml`, triggered by
  release-please tags on `main`; SBOM and SHA-256 checksums attached to each release.
- **Team:** one maintainer, who holds the author, reviewer and approver roles. The repository accepts
  no external pull requests (pull request creation is limited to collaborators).
- **Privacy:** Wardlight contacts Riot's APIs and, only when the user chooses them, LLM providers; update
  checks to GitHub Releases are disclosed and can be turned off.
- **Contact:** the maintainer's name and e-mail (filled in by the maintainer, not stored here).

## Code signing policy (publish only after approval)

> Free code signing provided by SignPath.io, certificate by SignPath Foundation.
>
> - Committers and reviewers: the maintainer ([@Thales-Lobo](https://github.com/Thales-Lobo))
> - Approvers: the maintainer
>
> Privacy: this program will not transfer any information to other networked systems unless
> specifically requested by the user or the person installing or operating it, except the update check
> described in `PRIVACY.md`, which can be turned off.

After approval: link this policy from the README and the release notes, add the SignPath signing step to
`release.yml` (after the build, before upload), and update DEPLOYMENT §1 and the README install steps.
