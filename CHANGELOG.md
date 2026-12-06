# Changelog

## 0.1.0 (2026-12-06)


### Features

* **backend:** add project skeleton with hexagonal layout ([#27](https://github.com/Thales-Lobo/wardlight/issues/27)) ([d4662d4](https://github.com/Thales-Lobo/wardlight/commit/d4662d43bd76c02cc846db70c799a3902e2ebd6b))
* **core:** recorder and replay through the same ports ([#77](https://github.com/Thales-Lobo/wardlight/issues/77)) ([6729241](https://github.com/Thales-Lobo/wardlight/commit/6729241209d810a76d3be483cd47866d003b32fa))
* **core:** typed event bus, game lifecycle and watcher with an SSE stream ([#68](https://github.com/Thales-Lobo/wardlight/issues/68)) ([f120435](https://github.com/Thales-Lobo/wardlight/commit/f1204352f256371d3a0bf75076c5c321b570e57b)), closes [#15](https://github.com/Thales-Lobo/wardlight/issues/15)
* **desktop:** add the desktop walking skeleton ([#32](https://github.com/Thales-Lobo/wardlight/issues/32)) ([9011d03](https://github.com/Thales-Lobo/wardlight/commit/9011d03b3618c89fbf66101c5b02c02f4a2e26c4)), closes [#8](https://github.com/Thales-Lobo/wardlight/issues/8)
* **riot-data:** Data Dragon adapter and catalog cache ([#69](https://github.com/Thales-Lobo/wardlight/issues/69)) ([7e1983f](https://github.com/Thales-Lobo/wardlight/commit/7e1983f9a71d4053c2d4737e5edd496c769aad7f)), closes [#11](https://github.com/Thales-Lobo/wardlight/issues/11)
* **riot-data:** Live Client Data adapter with name-free snapshots ([#75](https://github.com/Thales-Lobo/wardlight/issues/75)) ([ade6817](https://github.com/Thales-Lobo/wardlight/commit/ade681759a263e4a4bed17940d99a9b2f5000ba4))
* **riot-data:** read-only LCU adapter for client phase and champion select ([#74](https://github.com/Thales-Lobo/wardlight/issues/74)) ([0169677](https://github.com/Thales-Lobo/wardlight/commit/0169677955105d194d5156246400fbd4f09ebb50))
* **riot-data:** Riot API adapter with rate limiting and renew-key flow ([#76](https://github.com/Thales-Lobo/wardlight/issues/76)) ([1cffa4d](https://github.com/Thales-Lobo/wardlight/commit/1cffa4d21a95550a4243cb1d8881c7157fb1e1c7))
* **secrets:** secret store with environment, Docker, keyring and file backends ([#67](https://github.com/Thales-Lobo/wardlight/issues/67)) ([c174d4b](https://github.com/Thales-Lobo/wardlight/commit/c174d4b2df7340036349d82cf289cb9d5636cd20)), closes [#10](https://github.com/Thales-Lobo/wardlight/issues/10)
* **storage:** SQLite schema, migrations and repositories ([#63](https://github.com/Thales-Lobo/wardlight/issues/63)) ([3270ee3](https://github.com/Thales-Lobo/wardlight/commit/3270ee306ac7b0895807ca2c19d8dee1d8c80dcc)), closes [#9](https://github.com/Thales-Lobo/wardlight/issues/9)
* **web:** add the empty UI shell ([#28](https://github.com/Thales-Lobo/wardlight/issues/28)) ([ff6cc49](https://github.com/Thales-Lobo/wardlight/commit/ff6cc49a6fe060e60d5a8a8bf354851c549fbb50))


### Bug Fixes

* **api:** harden token, origin and host checks and add security headers ([#51](https://github.com/Thales-Lobo/wardlight/issues/51)) ([39cf9a9](https://github.com/Thales-Lobo/wardlight/commit/39cf9a9f14bc041dcd79f75106891e974a539bfc)), closes [#39](https://github.com/Thales-Lobo/wardlight/issues/39) [#40](https://github.com/Thales-Lobo/wardlight/issues/40) [#41](https://github.com/Thales-Lobo/wardlight/issues/41) [#46](https://github.com/Thales-Lobo/wardlight/issues/46)
* **deps:** bump cross-spawn from 7.0.6 to 7.1.2 in /web ([#64](https://github.com/Thales-Lobo/wardlight/issues/64)) ([4536c98](https://github.com/Thales-Lobo/wardlight/commit/4536c984357b8d4df2e83be5088d91a3ddca697c))
* **deps:** bump minimatch from 11.0.9 to 11.0.10 in /web ([#65](https://github.com/Thales-Lobo/wardlight/issues/65)) ([ed3c9f9](https://github.com/Thales-Lobo/wardlight/commit/ed3c9f9d6feab722525ce7f507109a22fdd37551))
* **desktop:** minimal webview capabilities and a stricter CSP ([#52](https://github.com/Thales-Lobo/wardlight/issues/52)) ([271ed28](https://github.com/Thales-Lobo/wardlight/commit/271ed289cd7e874e57c660c7d230a9809f0b914e)), closes [#42](https://github.com/Thales-Lobo/wardlight/issues/42)
* **logging:** redact secrets in nested values and exception text ([#49](https://github.com/Thales-Lobo/wardlight/issues/49)) ([f84efce](https://github.com/Thales-Lobo/wardlight/commit/f84efceae4c8e9a5073e43691aab5fef32c15d34)), closes [#37](https://github.com/Thales-Lobo/wardlight/issues/37)
* **release:** keep the release PR green and start at 0.1.0 ([#71](https://github.com/Thales-Lobo/wardlight/issues/71)) ([1d34e7e](https://github.com/Thales-Lobo/wardlight/commit/1d34e7eedb3bb73fbf6e4bd575e4d10ebc8e1592))
* **web:** no scrollbar on the tab bar at any window size ([#72](https://github.com/Thales-Lobo/wardlight/issues/72)) ([abb77b3](https://github.com/Thales-Lobo/wardlight/commit/abb77b3871982aa4c08a837f5b308a5c7513b389))


### Documentation

* add community files, Apache-2.0 license and docs CI ([#26](https://github.com/Thales-Lobo/wardlight/issues/26)) ([9ad56f7](https://github.com/Thales-Lobo/wardlight/commit/9ad56f7fc22e58a465c35944b065551d4156c5aa))
* add project specification, policy and design ([19f0090](https://github.com/Thales-Lobo/wardlight/commit/19f00906aa03003c8dac52d0ad621a02bf9c3a61))
* fold kickoff decisions into the documentation ([#25](https://github.com/Thales-Lobo/wardlight/issues/25)) ([bb3574d](https://github.com/Thales-Lobo/wardlight/commit/bb3574d455d84e4d2daddf6237be3bcc88222e63))
* **plan:** record M1 progress and notes for the next adapters ([#70](https://github.com/Thales-Lobo/wardlight/issues/70)) ([5a9111a](https://github.com/Thales-Lobo/wardlight/commit/5a9111af4471c0ba864297eb190f3a6c67796f43))
* product README, Mermaid diagrams checked in CI, shorter CLAUDE.md ([#57](https://github.com/Thales-Lobo/wardlight/issues/57)) ([34dbed5](https://github.com/Thales-Lobo/wardlight/commit/34dbed5393a2c399cf8e44d3da09a2de845bca01))
* **repo:** make Wardlight a personal project ([#55](https://github.com/Thales-Lobo/wardlight/issues/55)) ([e0f51c1](https://github.com/Thales-Lobo/wardlight/commit/e0f51c1c80b28e1fc2801e48e68498f35cd9c372))
* **security:** security model, Dependabot security updates and Docker hardening ([#48](https://github.com/Thales-Lobo/wardlight/issues/48)) ([d6ab9ea](https://github.com/Thales-Lobo/wardlight/commit/d6ab9ead2fdc71f1fb74394ebba2a980860ed564)), closes [#44](https://github.com/Thales-Lobo/wardlight/issues/44)
* **signing:** plan free code signing through SignPath Foundation ([#62](https://github.com/Thales-Lobo/wardlight/issues/62)) ([32c98d3](https://github.com/Thales-Lobo/wardlight/commit/32c98d3a01ed82c601444b35e11a7c518723d3f6))
* **spec:** add the pre-game loadout (runes, spells, skill order) ([#60](https://github.com/Thales-Lobo/wardlight/issues/60)) ([56b1312](https://github.com/Thales-Lobo/wardlight/commit/56b1312073a739c82381a464716b1e5c737c586e))
