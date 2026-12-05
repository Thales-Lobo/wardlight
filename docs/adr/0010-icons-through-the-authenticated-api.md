# ADR 0010: Game icons through the authenticated API, shown as blob URLs

- Date: 2026-12-05
- Status: accepted

## Context

The UI shows champion, item, rune and summoner spell icons from Data Dragon. Loading them from
`ddragon.leagueoflegends.com` in the webview would be remote content (SECURITY_MODEL B7, finding L2).
Serving them from the backend has two constraints: every `/api` path needs the token, which an
`<img src>` cannot send, and the API refuses cross-site no-cors loads (`Sec-Fetch-Site: cross-site`),
which is what an `<img>` from the desktop webview (`tauri.localhost`) to `127.0.0.1` is.

Options considered:

1. A public, token-free icon path outside `/api`, allowed in the CSP. Simple `<img>` tags, but it opens
   an unauthenticated route, needs exceptions in the cross-site rules, and lets any local page probe it.
2. **Icons under the API, fetched with the token, displayed as `blob:` URLs.**
3. Inline data URLs in API responses. Large responses, no caching.

## Decision

Option 2. `GET /api/catalog/icons/{kind}/{name}` serves PNGs from the Data Dragon cache, only for
objects that exist in the current catalog (it cannot be used to fetch arbitrary paths), with
`Cache-Control: private, max-age=604800, immutable`. The web app fetches icons through the typed client
(with the token), keeps them in the TanStack Query cache and renders `blob:` URLs. When the first
component that shows icons lands, `img-src` gains `blob:` in both the desktop CSP and the backend CSP;
no remote origin is ever allowed.

## Consequences

- No unauthenticated route and no exception to the API rules.
- Icons cost one authenticated request each on first use; the HTTP and query caches absorb repeats.
- Data Dragon is contacted only by the backend, which validates and caches what it downloads.
