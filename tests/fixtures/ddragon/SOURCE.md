# Data Dragon fixtures

Hand-trimmed excerpts in the shape of Riot's public Data Dragon files (`versions.json`,
`champion.json`, `item.json`, `runesReforged.json`, `summoner.json` of version 16.23.1, `en_US`), with a
few entries each. They contain no player data. Used by the Data Dragon adapter tests with
`httpx2.MockTransport`; the tests never reach the network.
