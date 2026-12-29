# NBA schedule fixture

A trimmed copy, in the shape of nba.com's season schedule
(`https://cdn.nba.com/static/json/staticData/scheduleLeagueV2_1.json`): `leagueSchedule.gameDates[].games[]`
with `gameCode`, `gameDateTimeUTC`, `gameStatus`, `gameStatusText`, `postponedStatus` and
`homeTeam`/`awayTeam.teamTricode`, the field names nba.com uses. Written by hand for K2,
because the build environment couldn't reach nba.com; K4 checks it against the real file
from the server. Holds a final game, a postponed one, two not played yet, and one from Dec 20.
