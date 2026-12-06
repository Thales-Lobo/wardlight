# Riot policy guardrails

Read this before building or changing anything that runs during a match. When in doubt, the feature
stays out and the question goes to the maintainer. This is our reading of Riot's public policies as of
November 2026, not a guarantee from Riot. Re-check the sources periodically.

## The principle

Riot's stance is that every player should have the same amount of information about the game. Riot only
takes issue with apps that give a measurable advantage or break its terms. Apps built on the official APIs
"should rarely" cause players problems. If an app was used to climb ranked, Riot may remove that season's
rewards; scripts and bots can lead to suspensions.

## Allowed (what Wardlight does)

- Static, preparation data before the match (plan, build, matchup, reminders).
- Training tools that show the player's own history and aggregate stats.
- Aggregate statistics that do not target specific players (our benchmarks).
- In game: only what the player can already see (scoreboard, items, announced events) and their own numbers.
- **Highlighting important decisions and offering choices.** Riot's policy says products should not remove
  decisions but may highlight the important ones.
- Post-game analysis of any depth.

## Grey zone (Wardlight avoids it)

- Imperative phrasing in game: "go to dragon", "back now", "don't split". Riot does not allow apps that
  dictate player decisions. Wardlight always shows 2–3 options with reasons and when each applies.
- Predictions such as "fight now, you're stronger" or live win probability.
- Sounds or flashing alerts (they also hurt the player).

## Forbidden (Wardlight never does it)

- Reading or writing game memory, injecting code, modifying game files. Since 2026-10-06 Riot blocks memory
  access for unknown apps and wants the official APIs to be the only path.
- Showing session information the player would not have: positions of unseen enemies, enemy jungler
  tracking, enemy camp timers.
- Tracking enemy ultimate cooldowns (Riot's own example), including manual "mark as used" buttons, and
  enemy summoner spell timers.
- Identifying or analyzing players the game hides (e.g. names in ranked champion select).
- Automating actions: buying items, leveling abilities, accepting queues, pushing anything into the client
  (rune pages, item sets, summoner spells, settings). Wardlight shows loadouts; the player sets them.
- MMR calculators or alternatives to the official ranking.
- Win rates for Augments or Arena items.
- Resembling Riot's games or client in style; Riot trademarks only where unavoidable.

## Project-level obligations

- Riot's legal boilerplate is shown in the README and in the app footer, "in a location that is readily
  visible to players". Exact text (checked against Riot's General Policies page on 2026-11-29):

  > Wardlight isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or
  > anyone officially involved in producing or managing Riot Games properties. Riot Games, and all
  > associated properties are trademarks or registered trademarks of Riot Games, Inc.

- API keys are never committed or bundled. Each user brings their own key (development or personal) and is
  responsible for using it within Riot's terms. If the project ever becomes a hosted service, it needs a
  registered product and a production key.
- Products must not "closely resemble Riot's games or products in style or function"; Riot logos and
  trademarks only where "inevitable to serve the core value of the product".
- Keep `docs/RIOT_POLICY.md` and the guardrail tests in sync with any policy change.

## Distribution and API keys

- Riot's general policies state: "All products must be registered in, and audited by Riot Games through
  the Developer Portal." Personal keys "should be used for products that are intended for just the
  developer or a small private community" and cannot be used for public consumption (including open
  alpha or beta tests).
- Wardlight bundles no key: every user runs their own instance with their own development or personal
  key. The maintainer's personal-key application registers Wardlight as a product.
- **Status (2026-11-29):** the maintainer applied for a personal API key for the product "Wardlight",
  used only by the maintainer's own instance. Until it is approved, development uses the development
  key (it expires every 24 hours and is pasted into `.env` when needed).
- **Open question for the maintainer before a public release (M7):** whether a publicly distributed
  installer, used by people with their own keys, needs its own product registration or a production key.
  Until decided, releases are labeled pre-release and the README tells users to get their own key.
- The LCU is used only for client phase and champion select; Riot says it "is not officially supported
  for use with third party applications", so the app works without it.

## How the code enforces this

1. **Live data allow-list.** The context sent to an LLM during a match is built only from: the pre-game
   plan, the player profile, Live Client Data fields and the Data Dragon catalog. No other data about the
   players in the match.
2. **Schema that forces options.** The live output is `{situation, options[2..3], build.options, watch_out}`;
   each option has a noun-phrase `title` (e.g. "River pressure with your jungler"), `why` and `applies_when`.
3. **Language guardrail** in `domain/guardrails.py`, per supported language: rejects text that starts with an
   imperative (go, do, buy, back, retreat, fight, don't...) or that mentions enemy cooldowns, unseen enemy
   positions or enemy-side timers. Rejected: one retry with a warning; rejected again: the card shows numbers only.
4. **Tests:** every live feature ships with guardrail tests, including forbidden examples.
5. **No third-party network calls during a match** other than the configured LLM provider.
6. **The game sources are read-only:** the LCU and Live Client adapters allow only `GET` on an
   allow-list of endpoints (client phase and champion select session; `allgamedata`). Loadouts are
   display only and there is no code path that writes to the client or the game. Guardrail tests
   (`tests/unit/adapters/test_lcu.py`, `test_live_client.py`) check every request sent, refuse other
   paths, and scan each adapter's code for any other HTTP verb or file write.
7. **Hidden identities are dropped at the edge:** the LCU adapter removes other players' identity fields
   from champion select payloads before anything else sees them; recordings used as fixtures are
   anonymized and a test enforces it. The domain type (`domain/champ_select.py`) has no identity
   fields, enemies carry only their locked champion, and a guardrail test feeds canary identities
   through the adapter and checks none comes out. In game, the Live Client adapter turns every
   player name (also inside events) into a slot number and drops it (`domain/live_game.py` has no
   name fields); a property test feeds generated names through it and checks none comes out.
8. **Desktop features stay passive:** "show the window when champion select starts" only brings the
   Wardlight window up; it never interacts with the League client, and notifications never make sound.

## Sources

- League of Legends developer policies: <https://developer.riotgames.com/docs/lol>
- General policies (includes the legal boilerplate): <https://developer.riotgames.com/policies/general>
- Riot's stance on third-party apps: <https://support.riotgames.com/en-us/riot/events/third-party-applications>
- Game memory access removal (Oct 2026): <https://support.riotgames.com/en-us/riot/performance/game-memory-access-removed-for-third-party-apps>
- API keys and rate limits: <https://developer.riotgames.com/docs/portal>
