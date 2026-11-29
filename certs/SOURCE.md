# Riot root certificate

`riotgames.pem` is Riot Games' public root certificate for the League of Legends game client APIs. The
backend uses it to verify TLS to the Live Client Data API (`https://127.0.0.1:2999`) and the League
Client API (LCU). Verification is never disabled; see `docs/ARCHITECTURE.md` §9.

| Field | Value |
|---|---|
| Source | <https://static.developer.riotgames.com/docs/lol/riotgames.pem> (linked from Riot's Game Client API docs, <https://developer.riotgames.com/docs/lol>) |
| Retrieved | 2026-11-29 |
| SHA-256 (file) | `da884275737f024b33c93ae5d28bdb002768a3cb73752ab40254a32218193521` |
| SHA-256 (certificate fingerprint) | `CA:8C:9D:32:5B:4C:DC:46:4C:6C:94:A5:85:C8:5E:91:EC:23:D4:0B:A5:BF:3A:E2:82:2B:95:1A:4A:50:4E:A3` |
| Subject / issuer | `C=US, ST=California, L=Santa Monica, O=Riot Games, OU=LoL Game Engineering, CN=LoL Game Engineering Certificate Authority` |
| Valid | 2013-12-04 to 2043-11-27 |

Checked on 2026-11-29: the LCU certificate (subject `CN=rclient`) is issued by this CA and verifies
against it (`openssl s_client -CAfile riotgames.pem` → `Verify return code: 0 (ok)`). Its subject does
not match any host name, so the LCU adapter keeps chain verification and relaxes only the host-name
check.

A test (`tests/unit/test_certs.py`) fails if the file changes without updating this table.
