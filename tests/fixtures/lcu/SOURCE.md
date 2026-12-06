# LCU fixtures

`champ_select_session.json` is **synthetic**: a ranked draft session written by hand in the shape of
`GET /lol-champ-select/v1/session`, with the field names the client uses. No real player data. Every
identity field (`gameName`, `tagLine`, `puuid`, `summonerId`, `obfuscated*`, `internalName`,
`playerAlias`, chat credentials) holds a `canary` value, so the guardrail tests can prove none of
them survives the mapping to the domain object. The enemy team also carries an assigned position and
summoner spells, which the client does not show and the adapter must not read.

Replace it with an anonymized recording once #16 can record a real champion select.
