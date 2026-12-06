# Live Client fixtures

`allgamedata.json` is **synthetic**: a ranked game at minute 15, written in the shape of
`GET /liveclientdata/allgamedata` as documented by Riot (sample payloads on the Game Client API page
of the developer portal) plus the Riot ID fields current games add (`riotId`, `riotIdGameName`,
`riotIdTagLine`). No real player data. Every player name is a `Canary …` value with a `CN…` tag, so
the guardrail tests can prove none of them reaches the snapshot.

It also holds the cases the adapter must handle:

- two players share a game name (`Canary Twin`), so an event naming only that is not mapped;
- events name players by bare game name and by full Riot ID, and some killers are a turret or a
  minion;
- one event has an invalid kind and one an invalid time (both dropped), and one has a kind the
  adapter does not know (kept, without its free text);
- one player is dead with a respawn timer.

Replace it with an anonymized recording once #16 can record a real game.
