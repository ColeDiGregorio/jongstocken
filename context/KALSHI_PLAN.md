# Kalshi section — Build Plan v1

2026-12-20 · proposed by @Jon · Status: **KX-D1–KX-D13 approved by Cole 2026-12-23 (review of PR #41). KX-D14 approved with a change 2026-12-28; KX-D7, KX-D13 and the tables updated, KX-D15 and KX-D16 added, from Cole's review of PR #43. K1 done (PR #43), K2 done (PR #44).**

A separate part of the site showing the paper bets Jon's Kalshi model makes on NBA games: what it picked, at what price, and how it did. There are two kinds, game winners (moneyline) and player props, with several bets possible on one game. They arrive automatically from Jon's trader. It looks like the rest of the site and never touches the game.

**What doesn't change:** picks, the lock, finalize, scoring, Standings, portfolios, the Wheel, the Wildcard and Research. None of them read Kalshi data or wait for it.

## Phase status

| # | Phase | Status |
| --- | --- | --- |
| K1 | Tables, the upload endpoint and its sign-in, reading picks (backend) | Done (PR #43) |
| K2 | Results job and the record (backend) | Done (PR #44) |
| K3 | The Kalshi page (frontend) | Done (PR #45); deploy with K4 |
| K4 | Turn it on: Cloudflare, server settings, Jon's uploader | In progress |

Same workflow as the game: one phase at a time, each on its own branch, with a CHANGELOG entry and manual test steps, then stop for Cole's confirmation.

## Decisions

| # | Proposal | Why |
| --- | --- | --- |
| KX-D1 | **An add-on.** Own router, services, tables and page. The game never reads it. No Kalshi points, and never part of Standings. | Same boundary as Research and the Wildcard. |
| KX-D2 | **These are paper picks, labeled "Paper" everywhere.** The trader places no orders. Profit and loss is what the picks would have made at the quoted ask, with an estimated fee. | Nobody should read it as real money. Showing real Kalshi trades would be a separate source (see "Not in v1"). |
| KX-D3 | **The trader pushes; the site doesn't pull.** The trader runs through the evening and settles on its bets game by game, shortly before each tipoff. It sends them to one endpoint as it makes them. | The picks exist only on Jon's side: Kalshi has no record of a paper pick. No Kalshi account key ever sits on Cole's server. |
| KX-D4 | **The upload signs in with a Cloudflare Access service token**, through a **second Access application covering only `/api/v1/kalshi/uploads`** (action Service Auth). The api checks that application's own AUD tag and maps the token's client ID to a player. Which claim holds the client ID (`common_name` or `service_token_id`; Cloudflare's docs disagree) can't be read from outside: Cloudflare sends the signed token only to the site, never back to the caller (checked 2026-12-28). So the api reads both, and a 200 from `deploy/check_upload.sh` in K4 confirms one of them holds it. | The site is behind Access, and its sign-in check refuses tokens without an email. A separate application means the token opens this one path and nothing else. `current_player` doesn't change. |
| KX-D5 | **Two new settings (core):** `CF_ACCESS_UPLOAD_AUD` and `KALSHI_UPLOAD_CLIENT_JON`. Empty → uploads answer 503 `kalshi_upload_not_configured`, the rest of the site is unaffected, and prod still starts. In prod with `CF_ACCESS_UPLOAD_AUD` empty, uploads answer 503 and never fall back to the dev sign-in (`DEV_USER_EMAIL`). | An add-on can't take the site down. |
| KX-D6 | **Two new tables, migration 0009 (core):** `kalshi_picks` and `kalshi_markets` (below). | Uploads are facts that can't be rebuilt, so they belong in the nightly backup. |
| KX-D7 | **A bet is final once received.** One per player and market; it can't be changed or withdrawn. The upload refuses a bet whose `starts_at` has passed by the server's clock. **Tipoff is checked against the game's start on Kalshi**, not only the trader's `starts_at`: the job compares each bet's `received_at` with the `start_date` of the game's `basketball_game` milestone on Kalshi, and a bet received after it is marked **"Late"**, shown, and left out of the record. A bet stays "Unchecked" (and out of the record) until that start has been read, and for good if there isn't exactly one matching game, its start isn't on the ticker's Eastern date, or it's postponed or cancelled. `received_at` is shown next to every bet. The one exception is KX-D14. | The trader takes `starts_at` from the NBA's lineups feed, so it can't be the only check: the record would rest on the trader's clock. The scheduled start is used, not the actual tip, because it's earlier and so stricter. The game is found from the market ticker (KX-D15), not from the trader's `game`. Kalshi's start, not nba.com's schedule: nba.com refused Cole's server, and Kalshi's starts matched ESPN's for 154 of 155 games from Dec 10 to 30 (the other was 17 minutes earlier, so stricter). Changed by Cole 2026-12-28. |
| KX-D8 | **The site gets results itself** from Kalshi's public market data (no key), in its own hourly job `settle_kalshi`. | The trader can't report its own score. Kalshi settles the market, so its result is the right one. |
| KX-D9 | **All three players can see the page**, including contracts and paper dollars. | Same as picks. Confirmed by Jon 2026-12-20; fine with Cole. |
| KX-D10 | **Nav:** "Kalshi" in the desktop masthead and `⌘K`. On phones the bottom bar stays at four tabs (RD-D5); the Wildcard tab gets a `Wildcard \| Kalshi` sub-bar, like Standings and Research. | Keeps the redesign's rules. Alternative: a fifth tab. |
| KX-D11 | **No new dependencies, colors, fonts or components.** | "Same UI." |
| KX-D12 | **Keyed by player from the start**, though only Jon uploads. | Costs one column now; saves a migration if someone else joins. |
| KX-D13 | **The api refuses impossible numbers.** `price` and `chance` strictly between 0 and 1; `contracts` a whole number of at least 1; `cost` at least `contracts × price` and at most that plus `0.07 × contracts × price × (1 − price)` rounded up to $0.0001, the standard taker fee. The fee is not recomputed exactly. `starts_at` and `picked_at` must be within 7 days of now. Bets on one game must agree on `game`, and each bet's `starts_at` must be within 30 minutes of the first saved bet on that game. A bad value refuses only that bet (`impossible_value`); the whole request gets a 422 only when it isn't the right shape (missing fields, wrong types, JSON floats). | Price and cost are the trader's own numbers (the ask when the bet is made, the fee by Kalshi's formula). Checking the bounds keeps a bug from writing an impossible record. The fee limit assumes Kalshi's `fee_multiplier` of 1, which all five NBA series had on 2026-12-28. The NBA sometimes moves a tipoff by a few minutes; K2 checks the real one, so a small shift isn't refused. Added by Cole 2026-12-23; per-bet refusals and the 30 minutes from his 2026-12-28 review. |
| KX-D14 | **A one-time import of Jon's earlier paper bets**, from 2026-12-19 until uploads are turned on. Cole runs it once on the server (`cli.py kalshi-import FILE --player jon`), after the first bet has arrived through the upload address. Imported bets are **not part of the main record**: they're shown with an "Imported" tag and summed on a line of their own. The import refuses any bet on a game that starts after the first uploaded bet was received, and runs only once at least one uploaded bet exists. The upload address still refuses late bets. | Jon wants his history from the start. These bets reached the site after their games, which is the same reason normal late bets are left out, so they get their own line. The cutoff keeps the import and the uploads from overlapping, and keeping it out of the upload address means the token can never add past bets. Approved by Cole 2026-12-28 with this change. |
| KX-D15 | **The market must be an NBA market for that game.** The ticker's series is one of `KXNBAGAME` (moneyline) or `KXNBAPTS`, `KXNBAREB`, `KXNBAAST`, `KXNBA3PT` (props), and must match `strategy`. Its event part must be the game's date in Eastern time and its two teams, as the trader builds it: `KXNBAPTS-26DEC28LALBOS-…` is LAL@BOS on 2026-12-28. The third part starts with one of the two teams. Anything else is refused (`unknown_market`). | Without it, a ticker for another game, or a market that isn't basketball, could be saved under a game it doesn't belong to. Found by Cole 2026-12-28. |
| KX-D16 | **A market Kalshi settles partway** (a settled value between 0 and 1) is shown as "Settled at 50¢", not won or lost. In the record it counts in bets, paper dollars in and profit and loss, but in neither won nor lost; the record shows how many there were. | A partway settlement can still make or lose money, so "Void" would be wrong. Found by Cole 2026-12-28. |

## How it works

```
Jon's trader ──each game's bets──▶ service token ──▶ Access (upload path only) ──▶ api ──▶ db
                                                       Kalshi public market data ──▶ worker ──┘
```

**Tables**

| Table | Holds |
| --- | --- |
| `kalshi_picks` | One row per paper bet: participant, game, tipoff, strategy (`moneyline` / `props`), what the bet is in words, NBA player (props only), market ticker, side (`yes` / `no`), price, model chance, contracts, cost (fee included), picked_at (trader's clock), received_at (ours), imported (yes / no), nba_start (the game's scheduled start on Kalshi, filled in by K2; empty until checked). Unique (participant, market ticker) |
| `kalshi_markets` | One row per market bet on: ticker, result (`yes`, `no` or `other`, as Kalshi gives it), settled value of YES (1, 0 or in between; NULL until settled), settled_at |

Prices and costs are NUMERIC(14,4), settled values NUMERIC(14,6) (Kalshi's `settlement_value_dollars` has up to 6 decimals), chances NUMERIC(12,8). Wins, profit and loss and the record are computed on request, never stored.

**Upload:** `POST /api/v1/kalshi/uploads`

```json
{
  "picks": [{"game": "LAL@BOS", "starts_at": "2026-12-29T00:30:00Z", "strategy": "props",
             "bet": "Example Player (BOS) 20+ points", "player": "Example Player",
             "market": "KXNBAPTS-26DEC28LALBOS-BOSEXAMPLE20-20", "side": "no", "price": "0.5000", "chance": "0.5300",
             "contracts": 3, "cost": "1.5525", "picked_at": "2026-12-28T23:58:00Z"}]
}
```

- Numbers are strings, read as `Decimal`. JSON floats are refused (422). Values outside KX-D13's bounds refuse only that bet (`impossible_value`), as does a market that fails KX-D15 (`unknown_market`).
- Sending a bet again changes nothing, so retries are safe. The same market with different details is refused (`pick_conflict`) and the first one stands.
- The answer lists each bet as saved, already had, or refused and why (`game_started`, `pick_conflict`, `game_mismatch`, …). One bad bet doesn't block the others.
- An empty list is accepted and saves nothing; it tests the connection.
- Limits: 100 bets a request, 64 KB, enforced in the api's own code (FastAPI and uvicorn set no body limit, and Cloudflare allows 100 MB).

**Paper result of a bet:** `contracts × payout − cost`, where payout is the settled value for a YES bet and 1 minus it for a NO bet. That also covers markets Kalshi settles in between (KX-D16).

**The record** counts uploaded bets that were received on time (KX-D7). Late and unchecked bets are shown but left out, and imported bets (KX-D14) are summed on their own line.

**The job `settle_kalshi`** (hourly at :20 and on worker start): asks Kalshi for markets whose game has started and which have no settled value yet, including its archive of older markets. Saved only once the market is `finalized`. An error leaves them for the next run. Rerunning changes nothing.

**Reading:** `GET /kalshi/today` (tonight's and unsettled bets, and when the last bet arrived), `GET /kalshi/record` (for each strategy and both together: bets, won / lost, paper dollars in, profit and loss, return), `GET /kalshi/history`. All need a signed-in player, like every other route.

## Phase K1 — Tables, upload, reading

- Migration 0009 and `db/models.py`; settings in `config.py` (core, Cole reviews).
- `api/access.py`: check a service token (same signature, issuer and expiry checks; its own AUD; the client ID instead of an email). Player sign-in is unchanged and still refuses service tokens.
- `api/kalshi.py`, `services/kalshi.py`. The upload route is mounted apart from the signed-in player routes. In local dev without Access settings it acts as `DEV_USER_EMAIL`, like the rest of the api.
- Tests: prod with Access set up but `CF_ACCESS_UPLOAD_AUD` empty answers 503 and never acts as `DEV_USER_EMAIL`; a body over 64 KB; bets on one game with a different `game`, and `starts_at` more or less than 30 minutes apart; tickers for another game, another date, another series or a non-NBA market (KX-D15); a bad number refusing only its own bet; every KX-D13 bound; wrong AUD, unknown client, expired and forged tokens, a player's token on the upload route and the upload token on player routes (all refused); the same bet twice; a changed bet; after tipoff; several bets on one game; a mix of good and refused bets; floats refused; migration up and down; the game's `week_results` unchanged.

**Done when** an upload on the local stack shows up in `/kalshi/today`, every refusal above is tested, and all existing tests pass unchanged, the access.py and `current_player` tests included.

## Phase K2 — Results and the record

- `providers/kalshi.py`: a small read-only client for public market data, with its own rate limit and a 10-second timeout, so an outage can't hold up the worker's other jobs. Not a `PriceProvider`. Markets Kalshi has moved to `/historical/markets` are read from there; K2 confirms it uses the same `result` and settlement value fields and records a fixture for it.
- The game's start for KX-D7's late check, from Kalshi's milestones (`/milestones?related_event_ticker=KXNBAGAME-26DEC28LALBOS`, the `basketball_game` milestone's `start_date`), read by the same job and client. The event is `KXNBAGAME-` plus the ticker's date and teams, for props too, never the `game` the trader sent. If it can't be read, bets stay "Unchecked" until a later run, however long that takes.
- `domain/kalshi.py` (core, pure): a bet's paper result, the record per strategy.
- Job `settle_kalshi` in `jobs/` (runs on Cole's server). A game's start is saved an hour after it, so a game moved before it was played is checked against its new time. A postponed or cancelled game, or one moved to another day, stays "Unchecked". One market or game whose request fails is skipped; the run stops when Kalshi looks down (a timeout, a 429), and three errors in a row end only that part (results or start check). Newest bets go first, so old ones that keep failing can't hold up new ones. Imported bets are settled however old; uploaded bets for 30 days after tipoff; the start check has no time limit.
- `cli.py kalshi-import FILE --player jon` (`--check` saves nothing): checks every row first and saves all or nothing; refuses bets before 2026-12-19, games that haven't started, bets made after their tipoff, and games starting after the first uploaded bet was received (KX-D14); refuses to run before any bet has been uploaded. Running it twice adds nothing. `--check` shows what it would add without saving.
- Tests on recorded Kalshi responses only, never live: YES and NO bets that win and lose, settled in between, not settled yet, archived, Kalshi down, rerun. The late check: on time, late, Kalshi unreachable, an odd response, a postponed game, a long outage. The import: a good file, a bad row, a second run, the date limits, the upload cutoff. The record: imported, late and unchecked bets left out; a partway settlement counted in neither won nor lost. Hand-checked profit and loss.

**Done when** a frozen-time run goes upload → tipoff → settled → record with hand-checked numbers, and the game's jobs run the same with Kalshi down.

## Phase K3 — The page `/kalshi`

Follows REDESIGN_PLAN.md (7/5 broadsheet split, existing tokens and `components/ui`).

- **Left:** Tonight's bets, grouped by game: the bet, side, price, model chance, cost, status badge. Below: past bets by day, with an "Imported" tag where it applies.
- Each bet shows when the site received it, and "Late" or "Unchecked" where that applies.
- **Right:** the record, moneyline and props apart and then together, with a "Paper" badge and "Last bet received 7:05 PM ET". Imported bets on a line of their own under it, with a note that earlier moneyline sizes weren't checked against the contracts on offer. A record on few bets says so.
- **Phone:** tonight's bets, then the record, then past bets.
- Loading, error, empty and data states. With nothing yet tonight: "No bets yet. They usually appear in the half hour before each game."
- `App.tsx`, `lib/nav.ts`, `CommandPalette.tsx`, Rules (a short section), `HOW_IT_WORKS.md`.

**Done when** `npm run build` and `npm test` pass and it works at 375 px and 1280 px, light and dark.

## Phase K4 — Turn it on

- **Cole:** make the Access application and service token, set the two settings, deploy, add the steps to DEPLOY.md. Turn on Cloudflare's notification for an expiring Access service token. Confirm the token works with `deploy/check_upload.sh` (KX-D4). Hand Jon the token privately, never in GitHub or chat.
- **Jon (his own repo):** the trader sends each game's bets as soon as it records them. Token in his git-ignored `.env`. If the site can't be reached it tries again until tipoff, and an upload problem never stops or delays the trader.
- **Earlier bets:** after the first night of uploads, Jon exports his saved bets from 2026-12-19 on to one file and sends it to Cole, who runs the import with `--check`, then for real.
- **Jon's trader fix:** moneyline bets use the real number of contracts on offer at the ask, as props already do.
- `deploy/check_access.sh` also sends a POST to the upload path and expects it to be refused.

**Done when** a real night's bets appear on the site before tipoff with nobody touching it, and a request without the token is refused.

## Not in v1 (each needs Cole's OK)

- **Real Kalshi trades.** Needs a read-only account key, and would show real balances and trades.
- A chart of paper profit over time. Other sports. Alerts.
