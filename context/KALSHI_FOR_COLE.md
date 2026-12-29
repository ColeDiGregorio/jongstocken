# Kalshi section for jongstocken: what Cole needs to do

2026-12-20 · The full plan is in [KALSHI_PLAN.md](KALSHI_PLAN.md).

## Summary

Jon wants a separate Kalshi page on jongstocken.com that shows the paper bets his NBA model makes, uploaded automatically before each game. Cole approved the plan on 2026-12-28; K1 (PR #43), K2 (PR #44) and K3 (PR #45) are done. It needed Cole's approval because it adds database tables, two server settings, a timed job and a second Cloudflare Access application.

The stock game doesn't change. Picks, the lock, scoring, Standings, portfolios, the Wheel and the Wildcard never read Kalshi data or wait for it.

**What Cole is asked to do**

1. Approve or change the decisions below.
2. Review and merge three pull requests, one at a time.
3. Create an upload-only token in Cloudflare.
4. Add two settings on the server and deploy.
5. Send Jon the token privately.

Jon, working with Claude, writes all the code, including the part that sends the bets. Steps 3 to 5 come last, and step 2 is done, so the next thing needed is step 3.

## How it works

Jon's trader settles on its bets about 30 minutes before each game, once lineups are confirmed, and sends them straight to the site.

```
Trader ──each game's bets──▶ Cloudflare Access ──▶ api ──▶ db
(Jon's laptop)               (upload path only)            ▲
                  Kalshi public results ──▶ worker ────────┘
```

1. The trader saves a game's paper bets and sends them to one new address, `/api/v1/kalshi/uploads`.
2. Cloudflare lets the request through only if it carries the upload token.
3. The api checks the token again, refuses any bet on a game that has started, and saves the rest.
4. The bets appear on the Kalshi page for all three players.
5. After the game, the server asks Kalshi for the result and updates the record.

These are **paper bets**. The trader places no real orders, and the page labels everything "Paper". The site never holds a Kalshi login or key.

## Decisions to approve

Cole approved KX-D1–KX-D13 on 2026-12-23 and KX-D14, with a change, on 2026-12-28. KX-D15 and KX-D16 come from his 2026-12-28 review. The IDs match the full plan, `context/KALSHI_PLAN.md`, in this folder.

| Decision | Why | Plan ID | Answer |
| --- | --- | --- | --- |
| Kalshi is an add-on with its own page, code and tables. No points, and never part of Standings. | The game can't be affected by it, like Research and the Wildcard. | KX-D1 | Approved 2026-12-23 |
| Jon's trader sends bets to the site. The site doesn't fetch them. | Paper bets exist only on Jon's side; Kalshi has no record of them. | KX-D3 | Approved 2026-12-23 |
| Uploads use a Cloudflare service token and a second Access application that covers only the upload path. | The token opens one path and nothing else. Player sign-in doesn't change. | KX-D4 | Approved 2026-12-23 |
| Two new settings in `config.py`. Left empty, uploads are off and the site runs as normal. | A missing setting can't take the site down. | KX-D5 | Approved 2026-12-23 |
| Two new tables, migration 0009. | Bets can't be rebuilt from anywhere else, so they belong in the backups. | KX-D6 | Approved 2026-12-23 |
| A bet is final once received, and it must arrive before tipoff. Small tipoff changes by the NBA are allowed; the job checks the real start. | Nobody can improve the record afterwards. | KX-D7 | Approved 2026-12-23 |
| A new hourly job on the server, `settle_kalshi`, gets results from Kalshi's public data. | Jon's trader doesn't report its own score. | KX-D8 | Approved 2026-12-23 |
| "Kalshi" joins the desktop menu. On phones it shares the Wildcard tab. | The redesign limits the phone bar to four tabs. A fifth tab is the alternative. | KX-D10 | Approved 2026-12-23 |
| A one-time import of Jon's earlier paper bets, from December 19 until uploads start. They're tagged "Imported" and summed on their own line, not in the main record. | Jon wants his history included. They reached the site after their games, like late bets. | KX-D14 | Approved with this change 2026-12-28 |
| Every market must be an NBA market for the game it's sent with: right series, date and teams. | A ticker from another game or another kind of market can't be filed under the wrong game. | KX-D15 | From Cole's review 2026-12-28 |
| A market Kalshi settles partway shows "Settled at 50¢". It counts in profit and loss but in neither won nor lost. | It can still make or lose money, so "Void" would be wrong. | KX-D16 | From Cole's review 2026-12-28 |

The page uses the site's existing look, with no new colors, fonts or packages.

**Confirmed by Jon:** Cole and Aditya can see each bet's size and paper dollars (KX-D9).

## Cole's steps

Do these in order. Steps 1 and 2 are done: all three pull requests are merged. The page goes live with the deploy in step 6. The same steps, shorter, are in [DEPLOY.md](DEPLOY.md), section 8.

### Step 1: Approve the plan

- [x] Answer the decisions above, or tell Jon what to change.
- [x] Merge the plan's pull request when Jon sends it. It only adds documents.

### Step 2: Review three pull requests

They come one at a time. The next one starts after Cole confirms the last.

| Pull request | What to look at closely |
| --- | --- |
| K1: upload, storage and reading | `db/models.py`, migration 0009, `config.py` and `api/access.py`. Player sign-in must still refuse service tokens, and the upload token must be refused everywhere else. |
| K2: results, record and the one-time import | `domain/kalshi.py` and the new job. The game's jobs must run the same when Kalshi is down. |
| K3: the page | The menu on desktop and phone, in light and dark. |

For each one:

- [x] The GitHub checks are green. They include the database tests, which are often skipped on a laptop.
- [x] The existing tests pass unchanged.
- [x] Press **Squash and merge**. `deploy/release.sh` only accepts pull requests Cole merged.

These can be deployed as they're merged. Uploads stay off until step 5.

### Step 3: Create the upload token in Cloudflare

Menu names can shift; these follow [Cloudflare's service token guide](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/).

- [ ] In the Cloudflare dashboard, go to **Zero Trust → Access controls → Service credentials → Service Tokens**.
- [ ] Select **Create Service Token** and name it `kalshi-upload-jon`.
- [ ] Pick a duration. One year is the default; uploads stop when it expires, so note the date.
- [ ] Select **Generate token**. Copy the **Client ID** and **Client Secret** into a password manager. The secret is shown only once.
- [ ] Turn on Cloudflare's notification for an expiring Access service token, so uploads don't stop silently.

### Step 4: Create the second Access application

This must be a new application. **Don't add the token to the existing `jongstocken` application**, because that would let it through to the whole site.

- [ ] Go to **Zero Trust → Access controls → Applications** and create a self-hosted application with a public hostname.
- [ ] Name: `jongstocken kalshi upload`.
- [ ] Domain `jongstocken.com`, no subdomain, path `api/v1/kalshi/uploads`, with no wildcard.
- [ ] Add one policy: action **Service Auth**, rule **Include → Service Token →** `kalshi-upload-jon`. Any other action would ask for a login instead.
- [ ] Don't add an Allow policy or any emails.
- [ ] Save, then copy this application's **Application Audience (AUD) Tag**. It's different from the main site's.

Cloudflare applies [the more specific path's rules first](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/app-paths), so the rest of the site keeps its email login.

### Step 5: Add two settings on the server

- [ ] `ssh homelab`, then `cd ~/docker/jongstocken` and `nano .env`.
- [ ] Add these two lines. Leave `CF_ACCESS_AUD` as it is.

```
CF_ACCESS_UPLOAD_AUD=<AUD tag from step 4>
KALSHI_UPLOAD_CLIENT_JON=<Client ID from step 3>
```

The Client Secret doesn't go on the server. Only Jon needs it.

### Step 6: Back up and deploy

- [ ] On the server, run `deploy/backup.sh` and check it says it wrote a dump.
- [ ] On the Mac, in the jongstocken folder:

```bash
git checkout main && git pull
deploy/release.sh --check
deploy/release.sh
```

- [ ] If it says the server already runs main, load the new settings with `docker compose up -d` on the server.
- [ ] On the server, look for problems:

```bash
docker compose ps
docker compose logs api --since 10m | grep -i -E "warn|error"
```

### Step 7: Check that strangers are still blocked

From a computer that isn't signed in to the site:

```bash
deploy/check_access.sh jongstocken.com
```

- [ ] Every line says `ok`. `EXPOSED` means a request got past Cloudflare: turn the token off and recheck step 4.
- [ ] The last line, `POST /api/v1/kalshi/uploads`, says 403. If it says 302 (the login page), the new application isn't covering that path: recheck step 4.
- [ ] The site still opens normally on a phone.

### Step 8: Give Jon the token

- [ ] Test the token yourself first, and note which claim holds the client ID (KX-D4): run `deploy/check_upload.sh jongstocken.com` on the Mac.
- [ ] Send the Client ID and Client Secret through a password manager share or in person. Never by GitHub, email or an AI chat.
- [ ] Jon saves them in the `.env` file on his laptop, which Git ignores, and sends a test upload with no bets in it.
- [ ] On the next game night, check that bets appear on the Kalshi page before tipoff.

### Step 9: Import Jon's earlier bets, once

The upload address refuses bets on games that have started, so past bets go in through the server instead. The command is added in K2. Run it after the first night of uploads: it refuses to run before any bet has been uploaded, and refuses bets on games after that.

- [ ] Get the file of earlier bets from Jon and copy it to the server.
- [ ] Copy it into the worker: `docker compose cp bets.json worker:/tmp/bets.json`.
- [ ] Run the import with `--check` first: `docker compose exec worker python -m app.cli kalshi-import /tmp/bets.json --player jon --check`. It shows what would be added and saves nothing.
- [ ] If the list looks right, run it again without `--check`. Running it twice adds nothing.

## Turning it off, and what can go wrong

**To stop uploads right away,** disable the token under **Service Tokens** in Cloudflare. The site and the game keep running, and bets already saved stay on the page.

**Don't undo it by removing migration 0009 from `main`.** The api runs migrations when it starts. If the database is at 0009 and the code no longer has that file, the api won't start. To hide the section, remove the page and leave the migration in place.

| If this happens | What you'll see | What to do |
| --- | --- | --- |
| The token leaks | Someone could post fake paper bets. They couldn't read or change anything else. | Delete the token, make a new one, update `KALSHI_UPLOAD_CLIENT_JON` and the Access policy |
| The token expires | New bets stop appearing | Refresh it in Cloudflare |
| A setting is missing | Uploads answer `kalshi_upload_not_configured`; the rest of the site is fine | Recheck step 5 |
| The AUD tag is from the wrong application | Every upload is refused | Use the tag from the new application |
| Jon's laptop is off or the site is down at game time | That game's bets never count, because late bets are refused | Nothing; this is on purpose |
| Kalshi is down | Results stay pending | Nothing; the job tries again every hour |
| Kalshi has no single game for a bet, or it's postponed | That game's bets stay "Unchecked" and out of the record | Nothing; tell Jon if it happens often |

## Technical details

This is the proposed design for reviewing the pull requests. It isn't needed for the Cloudflare or server steps.

### Upload request

`POST /api/v1/kalshi/uploads`, with the headers `CF-Access-Client-Id` and `CF-Access-Client-Secret`.

```json
{
  "picks": [{
    "game": "LAL@BOS",
    "starts_at": "2026-12-29T00:30:00Z",
    "strategy": "props",
    "bet": "Example Player (BOS) 20+ points",
    "player": "Example Player",
    "market": "KXNBAPTS-26DEC28LALBOS-BOSEXAMPLE20-20",
    "side": "no",
    "price": "0.5000",
    "chance": "0.5300",
    "contracts": 3,
    "cost": "1.5525",
    "picked_at": "2026-12-28T23:58:00Z"
  }]
}
```

- Money and chances are strings read as `Decimal`. Floats are refused.
- Sending the same bet twice changes nothing, so retries are safe.
- The same market with different details is refused, and the first bet stands.
- Each bet is answered separately, so one bad bet, including a bad number or a wrong market, doesn't block the others.
- An empty list is accepted and saves nothing. It's for testing the connection.
- At most 100 bets and 64 KB a request.

### Sign-in

The api checks Cloudflare's signed token the way it does for players: signature, issuer and expiry. For uploads it also requires the new application's AUD tag and matches the token's client ID to Jon. `current_player` is unchanged and still refuses tokens without an email.

### Tables (migration 0009)

| Table | Holds |
| --- | --- |
| `kalshi_picks` | One row per paper bet: who, game, tipoff, strategy, the bet in words, NBA player, market, side, price, model chance, contracts, cost with fee, when it was picked, when the site received it, whether it was imported, and the game's scheduled start on Kalshi once the job has checked it. One per person and market. |
| `kalshi_markets` | One row per market bet on: Kalshi's result, its settled value (up to 6 decimals) and when it settled |

Wins, profit and the record are worked out on request, never stored. A bet's paper result is `contracts × payout − cost`.

### The job

`settle_kalshi` runs hourly at :20 and when the worker starts. It asks Kalshi's public API about markets whose game has started and that have no result yet. Running it twice changes nothing, and an error waits for the next hour.

### Reading

| Address | Returns |
| --- | --- |
| `GET /api/v1/kalshi/today` | Tonight's and unsettled bets, and when the last bet arrived |
| `GET /api/v1/kalshi/record` | The record for game winners, player props and both together, imported bets on their own line, and how many late and unchecked bets were left out |
| `GET /api/v1/kalshi/history` | Past bets by day |

All three need a signed-in player, like the rest of the site.

### Tests

Tests use recorded Kalshi responses, never live calls. They cover wrong, expired and forged tokens, a player's login on the upload path, the upload token on every other path, late bets, repeated bets, and the game's results staying identical.

### Not included

Real Kalshi trades, charts of profit over time, other sports and alerts. Each would need Cole's approval separately.
