# Changelog

Every change gets an entry: date, phase or branch, what changed, and the parts it touched. Newest first.

## 2026-12-28 — check_upload.sh: drop the claim check that can't work (branch fix-check-upload)

**What:** `deploy/check_upload.sh` tried to show which claim of Cloudflare's signed token holds the client ID, reading it from a cookie. With the real token, Cloudflare sends no cookie back, so the script would have ended in an error after a successful test. That part is gone: a 200 already proves the site found the client ID, and the api reads both possible claims (KX-D4). DEPLOY.md also records what was set up in Cloudflare on 2026-12-28.

**Parts touched:** `deploy/check_upload.sh`, `context/DEPLOY.md`, `context/KALSHI_FOR_COLE.md`, `context/KALSHI_PLAN.md`, `context/CHANGELOG.md`.

**Manual test:** after uploads are deployed, `deploy/check_upload.sh jongstocken.com` with the real ID and secret → "ok". With a wrong secret → "NOT OK  HTTP 401" from Cloudflare.

## 2026-12-28 — Kalshi page: what an open bet makes if it wins (branch jon/kalshi-win-profit)

**What:** a bet with no result yet shows "cost · wins $5.83" under its cost: what it would make if it wins, that is its contracts × $1 less its cost (fees included). Worked out in the browser from the API's `contracts` and `cost` in exact micro-dollars, the one number on the page that isn't the API's own string; once the bet has a result the row shows the API's profit as before. Frontend only; no API, upload or database change.

**Parts touched:** `frontend/src/lib/kalshi.ts` (`winProfitText`), `frontend/src/screens/Kalshi.tsx`, `frontend/tests/kalshi.test.ts`, `context/CHANGELOG.md`.

**Tests:** `npm test` (88 passed), `npm run build`.

**Manual test:** open `/kalshi` with tonight's bet uploaded. Under its cost it reads "cost · wins $X", where X is contracts minus the cost (10 contracts costing $4.17 → $5.83). Once `settle_kalshi` has its result, the row shows "+$…" or "−$…" "on $cost" as before, with no "wins". Check at 375 px that the line fits.

## 2026-12-28 — Kalshi K4, site repo part: the upload check and the setup steps (branch kalshi-k4-setup)

**What:** `deploy/check_access.sh` also sends a POST without a token to `/api/v1/kalshi/uploads` and expects it to be refused. For every path it now also fails if the answer is the api's own error JSON (such as a 401 `not_signed_in`), which means the request got past Cloudflare; before, any 401 or 403 counted as ok. No answer at all is reported as an error, not as exposed. New `deploy/check_upload.sh` tests the upload token with an empty list and shows which claim holds the client ID (KX-D4), without showing or storing the secret. `context/DEPLOY.md` has a new section 8 for turning on uploads: token, second Access application, settings, checks, stopping and replacing the token. No app code changed.

**Parts touched:** `deploy/check_access.sh`, `deploy/check_upload.sh` (new), `context/DEPLOY.md`, `context/KALSHI_FOR_COLE.md`, `context/KALSHI_PLAN.md`, `context/CHANGELOG.md`.

**Manual test:** from a machine not signed in to the site, `deploy/check_access.sh jongstocken.com` → six lines, all `ok`. The upload line says 302 until the upload application exists, then 403. Once the token exists, `deploy/check_upload.sh jongstocken.com` → "ok" and the claim.

## 2026-12-28 — Kalshi K3: the Kalshi page (branch jon/kalshi-k3)

**What:** Phase K3 of context/KALSHI_PLAN.md. Frontend and docs only; no API change. New page `/kalshi`, "Paper" badge in its title and on the record. **Tonight:** today's bets by game (tipoff in ET), each with side, bet, game winner / player prop, contracts × price, the model's chance, when the site received it, and its cost; earlier bets still waiting on a result stay under their own day in past bets, never under Tonight. **Past bets:** by day, newest first, two weeks a page ("Show older", no earlier than 2026-12-19), with no bet listed twice. **Record:** game winners, player props, then together; imported bets on their own line under a dashed rule with the note about earlier moneyline sizes; how many bets were left out as late or unchecked; a note when it rests on fewer than 30 settled bets. Every number (profit, payout, money in, return) is the API's own string; the browser only words it. **Labels:** Won, Lost, Awaiting result, "Settled at 50¢" for a partway settlement read on the bet's own side (a NO bet on a market settled at 12.35¢ YES reads 87.65¢), Late, Imported, and Unchecked only once the game has started, so tonight's bets don't look like a problem. Loading, error and empty states in each panel; a Kalshi failure only affects this page. **Navigation:** "Kalshi" in the desktop masthead and ⌘K; on phones a `Wildcard | Kalshi` sub-bar under the Wildcard tab, and the bottom bar stays at four tabs (KX-D10). Rules has a short Kalshi section; HOW_IT_WORKS.md mentions the page, the job and the new words.

- **Fixed by Cole before merging:** past bets reload every 5 minutes and when the day changes, so a page left open past midnight no longer loses last night's bets; "No bets received yet" shows only once the data has loaded; "Last bet received" gives the date when it isn't today; the masthead's seven links fit at 768 px.
- **Files:** `frontend/src/screens/Kalshi.tsx` (new), `frontend/src/lib/kalshi.ts` (new, the wording), `frontend/src/api/types.ts`, `frontend/src/api/hooks.ts`, `frontend/src/lib/nav.ts`, `frontend/src/App.tsx`, `frontend/src/components/CommandPalette.tsx`, `frontend/src/screens/Rules.tsx`, `frontend/src/styles/app.css` (layout only: existing colors, fonts and `components/ui`; no new dependencies).
- **Tests:** `frontend/tests/kalshi.test.ts` (Tonight vs earlier bets, past days without repeats, cents and chances from strings, every label, partway on a NO bet, record text and notes), `frontend/tests/navigation.test.ts` (masthead, ⌘K, the phone sub-bar, four tabs). `npm run build` and `npm test` (87 passed).

**Parts touched:** `frontend/` as above, `context/HOW_IT_WORKS.md`, `context/KALSHI_PLAN.md`, `context/CHANGELOG.md`.

**Manual test (local stack):**
1. `npm run dev` with the api running. Open `/kalshi` at 1280 px: title with "Paper", Tonight empty ("No bets yet…"), Record with three lines and "No settled bets yet", Past bets empty.
2. Upload a bet as in K1's steps for a game tonight: it shows under Tonight with its game and tipoff, "Upcoming", no "Unchecked" badge. "Last bet received" shows its time in ET.
3. After `run settle_kalshi` once the game is over: it moves to Past bets tomorrow with Won / Lost (or "Settled at …"), and the record counts it.
4. At 375 px: the Wildcard tab is highlighted and shows `Wildcard | Kalshi`; the bottom bar still has four tabs. Order: Tonight, Record, Past bets. Repeat in dark mode.
5. Stop the api and reload `/kalshi`: each panel shows "Couldn't load this" with Retry; other pages work as before once it's back.
6. ⌘K, type "kalshi" → the page. Rules has a Kalshi section.

## 2026-12-28 — Kalshi K2: results, the on-time check, the record and the import (branch jon/kalshi-k2)

**What:** Phase K2 of context/KALSHI_PLAN.md, with the fixes from Cole's review of PR #44. No migration change (0009 as merged). New hourly job `settle_kalshi` (at :20 and on worker start), all from Kalshi's public data. **Results:** for each market of a bet whose tipoff has passed and that has no result, it reads `/markets/{ticker}`, else `/historical/markets/{ticker}`, and saves it only when `status` is `finalized` and `result` is `yes`, `no` or `scalar` (stored as `other`), with `settlement_value_dollars` as a Decimal (up to 6 places, 0 to 1); an empty result waits. Uploaded bets are asked about for 30 days after tipoff, imported bets however old. **On-time check (KX-D7):** an uploaded bet's game is `KXNBAGAME-` plus its ticker's date and teams, for props too, never `game`; its start is the `start_date` of that game's `basketball_game` milestone (`/milestones?related_event_ticker=…`), saved an hour after it. No single matching game, a start off the ticker's Eastern date, or a postponed or cancelled game leaves the bet "Unchecked", out of the record; there's no time limit on the check. **Failures:** one market or game whose request fails (400, 500, an odd body) is skipped and the rest carry on; the run stops when Kalshi looks down (a timeout, a 429), and three errors in a row end only that part (results or start check), keeping what was saved. Newest bets go first, so old ones that keep failing can't hold up new ones (added by Cole before merging). `GET /api/v1/kalshi/record`: on-time uploaded bets by strategy and together (settled bets only; `pending` apart), partway settlements in profit and loss but not won or lost (KX-D16), imported bets on their own line (KX-D14), late and unchecked counted apart. `python -m app.cli kalshi-import FILE --player jon [--check]`: the upload's fields, number and ticker checks; its own date limits (tipoff from 2026-12-19 and before the first uploaded bet, game started, picked within 3 days before tipoff, bounds checked before any date maths); all or nothing; twice adds nothing; runs only once a bet has been uploaded; a file that isn't UTF-8 gets a clear message.

- **Cole's review fixes:** game starts from Kalshi's milestones instead of nba.com, which refused his server (the nba.com client and fixture are gone); imported bets settled however old; no limit on the start check; an unexpected response skips that game and keeps the run's results; one bad market no longer blocks the rest; the import's UTF-8 message; real Kalshi responses as fixtures.
- **Client (`app/providers/kalshi.py`):** read-only, no key, 10-second timeout, at most 300 requests a run; `KalshiUnavailableError` (Kalshi down) apart from `KalshiRequestError` (one request).
- **Domain (`app/domain/kalshi.py`, pure):** `paper_result`, `timing`, `record`. The K1 view now uses them.
- **Services:** `services/kalshi_settle.py` (the job), `services/kalshi_import.py`, `services/kalshi.py` (`record`; the upload's checks split into `decode` and `value_problem` so the import shares them, behaviour unchanged).
- **Tests:** `tests/unit/providers/test_kalshi_clients.py`, record and paper results worked out by hand in `tests/unit/domain/test_kalshi.py`, `tests/integration/test_kalshi_k2.py` (upload → tipoff → settled → record; rerun; Kalshi down; a 429; one bad market; three errors in a row; old failing markets; odd milestone answers; a seven-week outage; old imported bets; game moved earlier = late; postponed; the import's limits). Fixtures in `tests/fixtures/kalshi`: real Kalshi responses saved 2026-12-28 (`real_*`: KXNBAGAME-26DEC27MINGSW-MIN settled no, KXNBAGAME-26NOV18UTALAL-UTA archived and settled yes, the MIN@GSW milestone, an empty milestone list), and made-up games in the same shape for the end-to-end tests, including the real MIN@GSW night. Backend 840 passed with Postgres; ruff clean.

**Parts touched:** core (Cole reviews): `backend/app/domain/kalshi.py`, `backend/app/db/models.py` (a comment only). Also `backend/app/providers/kalshi.py` (new), `backend/app/services/kalshi.py`, `backend/app/services/kalshi_settle.py` (new), `backend/app/services/kalshi_import.py` (new), `backend/app/api/kalshi.py`, `backend/app/db/repositories.py`, `backend/app/jobs/runner.py`, `backend/app/jobs/worker.py`, `backend/app/cli.py`, the tests and fixtures above, `context/KALSHI_PLAN.md`, `context/KALSHI_FOR_COLE.md`, `context/PLAN.md`, `context/CHANGELOG.md`.

**Manual test (local stack):**
1. Upload a bet as in K1's steps, on a real game tonight. `GET /api/v1/kalshi/record` → nothing counted, `left_out_unchecked: 1`.
2. An hour after tipoff, once Kalshi has finalized the market: `uv run python -m app.cli run settle_kalshi` → "1 market(s) settled … 1 bet(s) checked". Before it's finalized: "1 waiting".
3. `GET /api/v1/kalshi/record` → the bet in its strategy's line with Kalshi's result; `GET /api/v1/kalshi/history` → status and `on_time`. Run the job again → "nothing to do now".
4. Import: put two of Jon's earlier bets (Dec 19 on) in a file `{"picks": [...]}` with the upload's fields. `uv run python -m app.cli kalshi-import bets.json --player jon --check` → "would add 2 bet(s) … nothing saved". Without `--check` → "added 2". Again → "already saved, skipped: 2". Change one row's `contracts` → "pick_conflict", nothing saved.
5. Standings, Picks and Wildcard pages look exactly as before.

## 2026-12-28 — Kalshi K1: tables, the upload endpoint and its sign-in, reading picks (branch jon/kalshi-k1)

**What:** Phase K1 of context/KALSHI_PLAN.md, with the fixes from Cole's 2026-12-28 review. Migration 0009 adds `kalshi_picks` and `kalshi_markets` (KX-D6; settled values NUMERIC(14,6)). `POST /api/v1/kalshi/uploads` takes up to 100 bets (64 KB max, money as strings, no floats) and answers per bet: saved, already_had, or refused with a code (`impossible_value`, `unknown_market`, `game_started`, `starts_too_far`, `picked_in_future`, `picked_after_start`, `game_mismatch`, `pick_conflict`). A saved bet is final (KX-D7). The upload signs in with a Cloudflare Access service token checked against its own AUD (`CF_ACCESS_UPLOAD_AUD`), client ID from `common_name` or `service_token_id` mapped to Jon (`KALSHI_UPLOAD_CLIENT_JON`). In prod, or whenever Access is set up, an unconfigured upload answers 503 and never falls back to `DEV_USER_EMAIL`; in local dev without Access it acts as `DEV_USER_EMAIL` like the rest of the api. Player sign-in is unchanged and refuses the upload token. `GET /api/v1/kalshi/today` and `/kalshi/history` show bets with size, cost, status and (once K2 fills `kalshi_markets`) settled value, payout and profit; timing stays "unchecked" until K2. Nothing in the game reads these tables. Nothing calls Kalshi yet.

- **Cole's review fixes:** the market must be an NBA market of the bet's kind for its game and Eastern date (KX-D15, `unknown_market`); a bad number, decimal count, contract count or text refuses only that bet (422 stays for the wrong shape and for floats); bets on one game may differ on tipoff by up to 30 minutes from the first saved one; `last_upload_at` is now `last_bet_received_at`; a partway settlement is `settled_partway` with its `settled_value`, not "void" (KX-D16); a null character and `history?before=0001-01-01` no longer give a 500; `.env.example` lists the two settings.
- **Cole's fix before merging:** `starts_at` or `picked_at` more than 7 days from now refuses only that bet (`impossible_value`), before any date maths. A year-1 `starts_at` used to fail the whole upload with a 500, and a saved year-1 `picked_at` broke `/kalshi/today` and every later upload.
- **Domain (`app/domain/kalshi.py`):** Kalshi's taker fee ceiling, the KX-D13 number checks, and the KX-D15 market check, pure.
- **Sign-in (`app/api/access.py`):** the token checks moved into `_claims()` (player `email()` behaves the same); `ServiceTokenVerifier` adds the client-ID check.
- **Settings (`app/config.py`, `app/startup_check.py`, `.env.example`):** `CF_ACCESS_UPLOAD_AUD`, `KALSHI_UPLOAD_CLIENT_JON`; startup notes uploads are off, and warns if the upload AUD equals the main one.
- **Tests:** new `tests/unit/domain/test_kalshi.py`, `tests/unit/test_kalshi_upload_auth.py`, `tests/integration/test_kalshi_api.py`, two cases in `tests/unit/test_startup_check.py`; `tests/integration/test_migrations.py` now expects head 0009 and checks 0009 ↔ 0008. Backend 735 passed with Postgres; ruff clean. Existing access and `current_player` tests unchanged.

**Parts touched:** core (Cole reviews): `backend/migrations/versions/0009_kalshi_tables.py` (new), `backend/app/db/models.py`, `backend/app/config.py`, `backend/app/domain/kalshi.py` (new). Also `backend/app/api/access.py`, `backend/app/api/kalshi.py` (new), `backend/app/services/kalshi.py` (new), `backend/app/db/repositories.py`, `backend/app/main.py`, `backend/app/startup_check.py`, `.env.example`, the tests above, `context/` (KALSHI_PLAN, KALSHI_FOR_COLE, README, CHANGELOG).

**Manual test (local stack, no Access settings):**
1. `cd backend && uv run alembic upgrade head` → reaches 0009. `uv run alembic downgrade 0008 && uv run alembic upgrade head` works.
2. Start the api (`uv run uvicorn app.main:app --reload`) with `DEV_USER_EMAIL` set to Jon's email.
3. POST to `http://localhost:8000/api/v1/kalshi/uploads` a body `{"picks": [ ... ]}` with one bet on a real game later today, its ticker built for that game and date (example in `tests/integration/test_kalshi_api.py`, `bet()`). Answer: `saved: 1`.
4. Send it again → `already_had: 1`. Change `contracts` → refused `pick_conflict`. Another game's ticker, or `KXBTCD-…` → refused `unknown_market`. `"chance": "1.0000"` next to a good bet → that one refused `impossible_value`, the good one saved. `"price": 0.5` (a number) → 422.
5. `GET /api/v1/kalshi/today` → the bet, status `upcoming`, timing `unchecked`, `last_bet_received_at` set. `GET /api/v1/kalshi/history` → empty until the day is over; `?before=0001-01-01` → 422.
6. Standings, Picks and Wildcard pages look exactly as before.

## 2026-12-28 — Plan: Cole's review of K1; KX-D14 approved with a change; nothing built (PR #41)

**What:** From Cole's review of PR #43. KX-D14 approved with a change: imported bets are summed on their own line, not in the main record, and the import refuses games after the first uploaded bet. New KX-D15: a market must be an NBA market for the game it's sent with (series, Eastern date, teams), and K2 finds the NBA start from the ticker. New KX-D16: a partway settlement shows "Settled at 50¢" and counts in profit and loss but not in won or lost. KX-D13: a bad number refuses only its own bet; a tipoff may differ by up to 30 minutes between bets on one game. Tables: `nba_start` and `result` listed, settled values NUMERIC(14,6). "Last upload" is now "when the last bet arrived". Docs: KALSHI_FOR_COLE shows the approvals; README no longer says Draft; the 2026-12-20 entry said three tables, there are two. Before merging, Cole's final check updated PLAN.md's row (KX-D14–KX-D16), added a note about earlier moneyline sizes to K3, and added the token-expiry notification and the token claim check to KALSHI_FOR_COLE's steps.

**Parts touched:** context/ (KALSHI_PLAN, KALSHI_FOR_COLE, PLAN, README, CHANGELOG).

## 2026-12-24 — Plan: the Kalshi section approved with changes; nothing built (PR #41)

**What:** Cole's review (2026-12-23) approved KX-D1–KX-D13. KALSHI_PLAN.md now says where tipoff times come from and how late bets are handled (KX-D7: checked against the NBA's schedule, late bets shown but left out of the record), adds number checks (KX-D13), moves the one-time import of earlier bets to KX-D14 (still waiting for Cole), and adds Cole's checks to K1, K2 and K4. Row added to PLAN.md's build decisions.

**Parts touched:** context/ (KALSHI_PLAN, KALSHI_FOR_COLE, PLAN, CHANGELOG).

## 2026-12-20 — Plan: the Kalshi section — draft for Cole; nothing built (branch jon/kalshi-plan)

**What:** Jon asked for a separate section showing the picks from his Kalshi model, uploaded automatically. New context/KALSHI_PLAN.md (KX-D1–KX-D14, phases K1–K4): paper picks on their own page, pushed by the trader through a Cloudflare Access service token that opens only the upload path, results from Kalshi's public market data, a one-time import of Jon's earlier paper bets (from 2026-12-19), and nothing in the game reading any of it. It needs Cole's OK because it adds two tables (migration 0009), two settings, a timed job and a second Access application. KALSHI_FOR_COLE.md lists what Cole approves, sets up in Cloudflare and deploys. Docs only; no code changes.

**Parts touched:** context/ (KALSHI_PLAN new, KALSHI_FOR_COLE new, README, CHANGELOG).

## 2026-12-18 — Standings weekly shared ranks, scoring captions & Rules/docs clarity (branch redesign-rd6)

**What:** Fixed a Weekly Standings display bug where tied players got sequential ranks (`1, 2, 3`) instead of shared ranks (`1, 1, 3`) and void weeks showed numbered ranks instead of `—`. Added plain-English one-line metric captions on Standings, clarified missed-pick \$1 credit (Picks value vs. Shared) and Wildcard tie-for-last rules on `/rules`, and updated `context/HOW_IT_WORKS.md` to include the Wheel and Wildcard.

- **Weekly Shared Ranks & Metric Captions (`frontend/src/lib/standings.ts`, `frontend/src/screens/Standings.tsx`, `frontend/tests/standings.test.ts`):** Added pure `weeklyRanks()` helper matching the API's sort key (`effective_return_pct` + `missed`, returning `null` in void weeks) and `METRIC_NOTE` captions shown under `Sum of %`, `Wins`, and `Picks value`.
- **Rules & Docs (`frontend/src/screens/Rules.tsx`, `context/HOW_IT_WORKS.md`):** Clarified missed-pick \$1 credit in Picks value vs. Shared portfolio, added the 2-way tie for 2nd of 3 Wildcard example, and added the Wheel and Wildcard to `HOW_IT_WORKS.md`.

**Parts touched:** `frontend/src/lib/standings.ts` (new), `frontend/src/screens/Standings.tsx`, `frontend/src/screens/Rules.tsx`, `frontend/tests/standings.test.ts` (new), `context/HOW_IT_WORKS.md`, `context/CHANGELOG.md`.

## 2026-12-18 — Redesign RD6: Research split-pane, upgraded Finnhub charts & v2 docs (branch redesign-rd6)

**What:** Final phase (RD6) of `context/REDESIGN_PLAN.md` (§5F, RD-D7, RD-D9). Converts desktop Research into a 4/8 master-detail split-pane with 1-click "Pick [TICKER]" CTA, upgrades all Finnhub charts, adds 700ms directional live tick flashes, restyles Market & Calendar, removes the last temporary v1 token aliases, and updates `context/DESIGN.md` & `context/README.md` to v2.

- **Research Split-Pane & 1-Click Pick CTA (`frontend/src/screens/research/ResearchHome.tsx`, `frontend/src/screens/research/Stock.tsx`):** Desktop (`>= 1024px`) pins the live Search + Watchlist (with `ERN` urgent badge, live quote flash, and active indicator) + Recently Viewed rail on the left and the Stock Tearsheet on the right. Tearsheet header includes `ALLOWED`/`NOT ALLOWED`, exchange, cap, P/E, urgent `EARNINGS` tag, live price with 700ms `--tick-up`/`--tick-down` flash, `★ Watching` keycap, and 1-click primary Claret `Pick [TICKER]` keycap (submits/swaps your open-week pick with toast confirmation, or shows disabled `✓ Your Wk N pick` / `Picked by [Name]` when already picked). Phone renders a horizontal scrollable watchlist chip strip above the single-column tearsheet.
- **Upgraded Finnhub Charts (`frontend/src/components/charts/ResearchCharts.tsx`):**
  - `RangeBar`: 52-week gauge with `% from high` readout and inverted-ink pin.
  - `RecBars`: Wall St Consensus stacked Buy/Hold/Sell bar with latest headline count (`Buy · Hold · Sell · N analysts`) and monthly trend.
  - `PairedEpsBars`: Paired Actual (solid `--gain` beat / `--loss` miss) vs Estimate (dashed `--band`) clickable quarterly bars updating a live headline readout (`Q4 '26: Actual $X vs Est $Y · BEAT/MISS`).
  - `ColumnBars` & tabbed Fundamentals panel (`Quarterly EPS | Annual Revenue | Insider Sentiment`): Annual Revenue columns with YoY `%` growth printed above, and zero-centered Insider MSPR bars (`−100` to `+100`).
- **Live Tick Flash, Market & Calendar (`frontend/src/screens/research/parts.tsx`, `Market.tsx`, `Calendar.tsx`, `MarketStrip.tsx`):** Added `useTickFlash` (`700ms` directional `--tick-up`/`--tick-down` flash across Stock header, Watchlist, and `MarketStrip`); restyled `Market.tsx` (8/4 broadsheet) and `Calendar.tsx` (flat broadsheet panels).
- **Cleanup & Docs:** Removed the final legacy v1 token aliases (`--border`, `--divider`, `--border-strong`, `--accent`) from `tokens.css` and unused `ResearchTabs`; updated `context/DESIGN.md`, `context/README.md`, and `context/REDESIGN_PLAN.md` to mark v2 RD1–RD6 complete.
- **Tests:** Frontend `npm run build` and `npm test` (63/63 passing across 10 files) and backend `uv run pytest` (365/365 unit tests passing; 225 integration tests skipped without `TEST_DATABASE_URL`) all green.

**Parts touched:** `frontend/src/components/charts/ResearchCharts.tsx`, `frontend/src/screens/research/ResearchHome.tsx`, `frontend/src/screens/research/Stock.tsx`, `frontend/src/screens/research/Market.tsx`, `frontend/src/screens/research/Calendar.tsx`, `frontend/src/screens/research/parts.tsx`, `frontend/src/components/MarketStrip.tsx`, `frontend/src/styles/app.css`, `frontend/src/styles/tokens.css`, `context/DESIGN.md`, `context/README.md`, `context/REDESIGN_PLAN.md`, `context/CHANGELOG.md`.

## 2026-12-18 — Redesign RD5: Wildcard 7/5 broadsheet & Rules editorial pass (branch redesign-rd5)

**What:** Phase RD5 of `context/REDESIGN_PLAN.md` (§5E, §5G). Restyles Wildcard into a 7/5 broadsheet split with an inline active rule & `0–5` wager card, deduplicates Wildcard form logic into `WildcardParts.tsx`, and restyles Rules as a `68ch` broadsheet feature article reflecting the silent Wheel benchmark.

- **Wildcard (`frontend/src/screens/Wildcard.tsx`, `frontend/src/components/WildcardParts.tsx`, `frontend/src/screens/ThisWeek.tsx`):** Extracted shared `WildcardOpen` + `RuleQuote` into `WildcardParts.tsx` so Today and `/wildcard` share one implementation (removing ~210 duplicate lines from `ThisWeek.tsx`). Desktop `/wildcard` uses a 7/5 broadsheet split (`1px` vertical column divider): left 7 cols hold strictly separated **Wildcard Points** (signed `+`/`−` in `--gain`/`--loss`, `Leader` badge) and **Regular Points** (`+5 / +3 / +1`, `Separate` badge and explicit never-combined note); right 5 cols hold the active open week's rule card with inline ticker check + `0–5` keycap wager selector and **Past Wildcard Weeks** archive below. Phone places the active rule & wager card on top, followed by Wildcard Points, Regular Points, and Past Weeks.
- **Rules (`frontend/src/screens/Rules.tsx`):** Restyled as a `68ch` broadsheet reading column (`15px` / `1.65` line-height, Fraunces section headings with `1px` top rules) and updated the Wheel section to reflect the silent inline benchmark (no separate Wheel page or slot machine; `frontend/content/rules.md` did not exist — rules copy lives in `Rules.tsx`).
- **Tests:** `npm run build` and `npm test` pass (63 tests across 10 files).

**Parts touched:** `frontend/src/screens/Wildcard.tsx`, `frontend/src/components/WildcardParts.tsx`, `frontend/src/screens/ThisWeek.tsx`, `frontend/src/screens/Rules.tsx`, `frontend/src/styles/app.css`, `context/CHANGELOG.md`.

## 2026-12-18 — Redesign RD4: Standings 8/4 broadsheet, Portfolios ledger & master-detail History (branch redesign-rd4)

**What:** Phase RD4 of `context/REDESIGN_PLAN.md` (§5B, §5C, §5D, RD-D9). Restyles Standings and Portfolios into 8/4 broadsheet splits and upgrades History + Week Detail into a Desktop 6/6 master-detail split-pane with Phone drill-down.

- **Standings (`frontend/src/screens/Standings.tsx`):** Converted to an 8/4 broadsheet split with `1px` vertical column divider on desktop (`>= 1024px`). Left 8 cols carry the keycap period (`Weekly | Monthly | Overall`) and metric (`Sum of % | Wins | Picks value`) selectors, ranked table with `Leader` badge and tabular mono figures, and a dashed Wheel benchmark row at the bottom of `Sum of %`. Right 4 cols carry the `vs the Wheel` ledger (`W–L–T · edge`, `Losing to the Wheel` badge, zero `/wheel` links).
- **Portfolios (`frontend/src/screens/Portfolios.tsx`):** Added player keycap switcher (`Cole (You) | Jon | Aditya | Shared`), 3-column ruled Hero Ledger Strip (`Current Value | Dollars Put In | Total Return`), Holdings table with `FROZEN · CASH` warn badge and primary Claret `Roll over` keycap opening the solid broadsheet Rollover modal/sheet, and an 8/4 right rail with horizontal Players Compared bars plus a quiet dashed read-only Wheel `$1/spin` portfolio benchmark line (`useWheelPortfolio()`).
- **History, Week Detail & WeeklyDots (`frontend/src/screens/History.tsx`, `frontend/src/screens/WeekDetail.tsx`, `frontend/src/components/charts/WeeklyDots.tsx`):** Upgraded `WeeklyDots` with `--rule` / `--rule-strong` 0% baseline, dashed `--wheel` vertical tick, and clickable rows. Desktop (`>= 1024px`) renders a 6/6 master-detail split (Dot Plot + newest-first Weeks Archive with `--band` + `3px solid var(--claret)` active indicator on the left; sticky inline `WeekDetailPanel` with box score, dashed Wheel benchmark, and Wildcard card on the right; `/history/:weekId` pre-selects that week). Phone/tablet (`< 1024px`) preserves clean drill-down to `/history/:weekId` with a tactile keycap `← Back to History` button.
- **Tests:** `npm run build` and `npm test` pass (63 tests across 10 files).

**Parts touched:** `frontend/src/screens/Standings.tsx`, `frontend/src/screens/Portfolios.tsx`, `frontend/src/screens/History.tsx`, `frontend/src/screens/WeekDetail.tsx`, `frontend/src/components/charts/WeeklyDots.tsx`, `frontend/src/styles/app.css`, `context/CHANGELOG.md`.

## 2026-12-18 — Redesign RD3: Today broadsheet front page, diverging race chart & phone pick sheet (branch redesign-rd3)

**What:** Phase RD3 of `context/REDESIGN_PLAN.md` (§5A, RD-D5, RD-D8). Rebuilds the Today (`/`) screen as a 12-column broadsheet front page with a dynamic headline, zero-centered diverging live race chart with vertical dashed Wheel benchmark line, 1-tap watchlist quick-swap chips, and a thumb-zone phone bottom sheet for pick + Wildcard editing.

- **Dynamic Front-Page Headline (`frontend/src/lib/today.ts`, `frontend/src/screens/ThisWeek.tsx`):** Computes the Fraunces headline purely from `/weeks/running` + `/weeks/current` (leader + margin + ticker, tie, provisional ended, awaiting prices, open week, or empty state) with a live/status badge and `2px` strong editorial rule.
- **Diverging Race Chart & Silent Wheel Benchmark (`frontend/src/components/charts/LiveBars.tsx`, `frontend/src/components/WheelParts.tsx`):** Upgraded `LiveBars` to zero-centered horizontal diverging bars (`--gain` right, `--loss` left, strong `0%` axis), sorted best return first, with a vertical dashed `--wheel` reference line labeled `Wheel +X.XX%` across all rows. Each clickable row links to `/research/:ticker` with player dot, ticker, `start → latest`, `Earnings`, and `Ahead of Wheel` / `Behind Wheel` badges. Added `WheelBenchmarkRow` (`— The Wheel · TICKER ($price) · return`) below the race linking to `/research/:ticker` (never `/wheel`).
- **Action Column & 1-Tap Watchlist Swap (`frontend/src/screens/ThisWeek.tsx`):** Desktop uses a 7/5 broadsheet split with a `1px` vertical column rule. Right column houses Your Open Pick (`Card hero`), 1-tap Watchlist Quick-Swap keycap chips (`.btn.chip`, also available while viewing your current pick to jump straight into editing), Wildcard Quick Panel (Fraunces rule quote, `0–5` keycap wager selector, live stake text, `Season table →`), and compact ruled Next Week's Picks rows.
- **Thumb-Zone Phone Bottom Sheet (`frontend/src/components/PickSheet.tsx`):** On `< 768px`, replaces the inline forms with a compact "Your week slip" summary card that opens `PickSheet` in the thumb zone with a `Regular Pick | Wildcard` keycap switcher, ticker validation, watchlist chips, and `0–5` wager keycaps.
- **Tests:** `npm run build` and `npm test` pass (63 tests across 10 files, including 3 new test suites in `frontend/tests/today.test.ts`).

**Parts touched:** `frontend/src/screens/ThisWeek.tsx`, `frontend/src/components/charts/LiveBars.tsx`, `frontend/src/components/PickSheet.tsx` (new), `frontend/src/components/WheelParts.tsx`, `frontend/src/lib/today.ts` (new), `frontend/src/styles/app.css`, `frontend/tests/today.test.ts` (new), `context/CHANGELOG.md`.

## 2026-12-18 — Redesign RD2: masthead shell, ⌘K quick jump, 4-tab phone nav & hide Wheel UI (branch redesign-rd2)

**What:** Phase RD2 of `context/REDESIGN_PLAN.md` (RD-D4, RD-D5, RD-D6, RD-D10). Replaces the v1 232px desktop sidebar and cramped phone top-bar text links with the broadsheet shell, adds `⌘K` Quick Jump, and retires the Wheel spinner UI while keeping the Wheel backend and silent benchmark untouched.

- **Top Newspaper Masthead (`frontend/src/App.tsx`, `frontend/src/lib/nav.ts`, `frontend/src/components/MarketStrip.tsx`):** Removed the desktop left sidebar completely. Desktop/tablet (`>= 768px`) now uses an Edition Utility Bar (`EDITION WK NN · Day, Date ET`, inline scrolling `MarketStrip` on `>= 1024px`, signed-in player, `Rules`, `ThemeSwitch`), Main Masthead (`Jongstocken`, claret lock countdown badge, horizontal primary nav `Today · Standings · Portfolios · History · Wildcard · Research` with `2px` claret active underline, and `⌘K` Quick Jump trigger), and a quiet Colophon footer.
- **Global `⌘K` Command Palette (`frontend/src/components/CommandPalette.tsx`):** Opens via `⌘K` / `Ctrl+K`, `/` (guarded against focused form inputs), or the masthead button. Searches your watchlist instantly, Finnhub/allowed tickers with a `250ms` debounce, and all direct routes with keyboard navigation (`↑`/`↓`/`Enter`/`Esc`).
- **Phone 4-Tab Shell (`< 768px`):** Compact masthead with title + lock subline and icon-only `Rules` + `ThemeSwitch` buttons (`44px` touch targets; zero text links in the top bar), slim market tape below, 4-tab sticky bottom bar (`Today · Standings · Research · Wildcard`), and 3-button keycap sub-bars for Standings (`Standings | Portfolios | History`) and Research (`Stocks | Market | Calendar`, also shown on desktop/tablet Research pages).
- **Hide Wheel UI (RD-D6):** Removed `Wheel.tsx`, `SlotMachine.tsx`, `RouletteWheel.tsx`, `lib/slot.ts`, `tests/slot.test.ts`, unused `useWheelReel`, Wheel machine CSS (~270 lines), and retired `--jackpot`/`--roulette-*` tokens; removed `/wheel` links from `App.tsx`, `ThisWeek.tsx`, and `Portfolios.tsx`; `/wheel` and `/portfolios?show=wheel` redirect cleanly to `/`. Backend Wheel jobs and `/api/v1/wheel/*` remain untouched.
- **Tests:** `npm run build` and `npm test` pass (60 tests across 9 files, including 7 new tests in `frontend/tests/navigation.test.ts`).

**Parts touched:** `frontend/src/App.tsx`, `frontend/src/lib/nav.ts` (new), `frontend/src/components/CommandPalette.tsx` (new), `frontend/src/components/MarketStrip.tsx`, `frontend/src/api/hooks.ts`, `frontend/src/screens/ThisWeek.tsx`, `frontend/src/screens/Portfolios.tsx`, `frontend/src/screens/research/parts.tsx`, `frontend/src/styles/app.css`, `frontend/src/styles/tokens.css`, `frontend/tests/navigation.test.ts` (new), deleted `Wheel.tsx`/`SlotMachine.tsx`/`RouletteWheel.tsx`/`lib/slot.ts`/`tests/slot.test.ts`, `context/CHANGELOG.md`.

## 2026-12-18 — Redesign RD1: design system foundation (branch redesign-rd1)

**What:** Phase RD1 of `context/REDESIGN_PLAN.md` ("Modern Financial Broadsheet"). Replaces v1 SaaS tokens, Inter font, rounded drop-shadow cards, and glassmorphism with the broadsheet visual foundation while keeping all routes, layout shell, and backend contracts intact (those move in RD2–RD6).

- **Fonts (RD-D2):** Uninstalled `@fontsource-variable/inter`; installed and self-hosted `@fontsource-variable/fraunces` (display serif), `@fontsource-variable/source-sans-3` (UI sans), and `@fontsource/ibm-plex-mono` (weights 400–700 for tickers, prices, %, countdowns) in `frontend/src/main.tsx`.
- **Tokens (`frontend/src/styles/tokens.css`, `frontend/index.html`):** Rewrote tokens for FT Salmon Paper light mode (`#FAF1E6`) and Warm Charcoal dark mode (`#161412`), updated `theme-color` meta/boot script in `index.html`. Three WCAG AA contrast adjustments beyond the plan table: added `--on-claret` (`light-dark(#ffffff, #161412)` so dark-mode primary keycap text hits 5.9:1 instead of 3.1:1), added `--rule-field` (`light-dark(#8f8071, #756b60)` for >= 3:1 WCAG 1.4.11 input/button borders), and nudged light `--gain` (`#0a6c75`) and dark `--claret-soft` (`0.13` alpha) so every badge and `--band` pair stays >= 4.5:1. Legacy aliases (`--border`, `--divider`, `--border-strong`, `--accent`, Wheel machine tokens) stay temporarily for RD2/RD4/RD6 screens.
- **Broadsheet styles & primitives (`frontend/src/styles/app.css`, `frontend/src/components/ui/index.tsx`):** Removed all `backdrop-filter` glassmorphism, radial glows, and card drop shadows/hover lift. Panels (`Card`, plus new `flat` variant) use square corners and `1px` rules (`--rule` / `--rule-strong`). Buttons, chips, and segmented controls use the Tactile Keycap recipe (6px radius, beveled top highlight, bottom edge shadow that compresses `2px` on `:active`, reduced-motion safe). Added `Button` and `Rule` primitives, expanded `BadgeKind` with `loss` and `urgent`, rendered `Return` in `--font-mono`, fixed `Tabs` so `segmented` keycap rows skip the sliding underline, and switched `Skeleton` to a warm `--band` pulse.
- **Tests:** `npm run build` (`tsc --noEmit && vite build`) and `npm test` pass (59 tests across 9 files, including 11 new automated WCAG AA contrast & font-stack checks in `frontend/tests/tokens.test.ts`).

**Parts touched:** `frontend/package.json`, `frontend/package-lock.json`, `frontend/index.html`, `frontend/src/main.tsx`, `frontend/src/styles/tokens.css`, `frontend/src/styles/app.css`, `frontend/src/components/ui/index.tsx`, `frontend/tests/tokens.test.ts` (new), `context/CHANGELOG.md`.

## 2026-12-18 — Docs: sector groups kept as built (branch docs-sector-groups)

**What:** Cole decided to keep the Wildcard's sector groups as built in WC1: Media in Consumer, Telecommunication in Technology, Chemicals and Metals & Mining in Industrials, Real Estate in no group. Recorded in PLAN's decisions and WILDCARD_PLAN. Docs only; no code changes.

**Parts touched:** context/ (PLAN, WILDCARD_PLAN, CHANGELOG).

## 2026-12-18 — Docs: last deploy is PR #35 (branch docs-deployed-pr35)

**What:** The Wildcard (PRs #30–#35) was deployed 2026-12-18 with `deploy/release.sh`, after a database backup (`jongstocken-20261218T152308Z.dump`, copied to Google Drive). On the server: checkout at #35 (`1eecb48`), migration 0007 → 0008 ran, api and worker healthy, no warnings; the worker drew week 3's Wildcard, "Tickers starting with S". PLAN's handoff, README and WILDCARD_PLAN now say WC1–WC3 are done and deployed. Docs only; no code changes.

**Parts touched:** context/ (PLAN, README, WILDCARD_PLAN, CHANGELOG).

## 2026-12-18 — The Wildcard WC3: frontend (branch wildcard-wc3)

**What:** Phase WC3 of context/WILDCARD_PLAN.md (WC2 merged by Cole in PR #34). The Wildcard on the site: a card on This week to enter it, its own page with the season tables, a section on a week's page, and its rules. No backend changes. With no Wildcard drawn, This week, Standings and History look as before (apart from the new nav entry and Standings' one-line link).

- **This week:** a Wildcard card under the Wheel's, shown once a rule is drawn: the rule, your Wildcard (ticker with a live "fits?" check, a 0–5 wager, Change / Keep like the pick; "make your regular pick first" without one), everyone's picks and wagers, and the running week's places so far (provisional) or its points once scored.
- **New page `/wildcard`:** Wildcard points, then Regular points (+5/+3/+1; never added together), a season switcher, and each week's rule and points linking to the week. In the desktop and tablet nav ("Wildcard", new card icon) and as a phone top-bar link.
- **Week detail:** a Wildcard card under the Wheel's: picks and wagers, then places, returns and points; "Not entered" with the reason.
- **Standings:** unchanged, plus one line linking to the Wildcard page. **Rules:** a new "The Wildcard" section.
- Error words for the Wildcard's codes in `lib/format.ts`; the API's own words for a rule miss ("MSFT doesn't start with A.") and a taken stock.
- Tests: frontend 48 passing (4 new in `tests/wildcard.test.ts`: points and wager words, places so far with shared places at 8 decimals, seasons, error words). Backend unchanged (590 passing). Checked on the local stack at 390 px and 1280 px, light and dark: entering a Wildcard (rule miss, not-allowed stock, fits, save, wager-only change), and running and scored weeks with mocked API data.

**Parts touched:** frontend/src (App, api/types, api/hooks, lib/format, lib/wildcard new, components/WildcardParts new, components/ui (one icon), screens/ThisWeek, screens/Wildcard new, screens/WeekDetail, screens/Standings, screens/Rules), frontend/tests/wildcard.test.ts new, context/ (WILDCARD_PLAN, PLAN, ARCHITECTURE, DESIGN, README, CHANGELOG). Core for Cole's review: frontend/src/api (types, hooks) and components/ui (the new `Icons.wildcard`).

## 2026-12-18 — The Wildcard WC2: API (branch wildcard-wc2)

**What:** Phase WC2 of context/WILDCARD_PLAN.md (WC1 merged by Cole in PR #33). Making a Wildcard pick, checking a stock against the rule, the Wildcard in week views, and a season's tables. No new tables or migrations. Standings and every existing field are unchanged.

- New router `api/wildcard.py`: `PUT /weeks/{id}/wildcard/{participant_id}` with `{ticker, wager}` (errors `not_your_pick`, `pick_locked`, `wildcard_not_drawn`, `regular_pick_required`, `invalid_wager`, `invalid_ticker`, `ticker_not_allowed`, `ticker_taken`, `wildcard_rule_not_met` with what was seen, `wildcard_unverifiable`, `wildcard_check_unavailable`); `GET /wildcard/check?ticker=`; `GET /wildcard/season/{year}` (Wildcard and Regular tables, never added together; week-by-week breakdown; weeks still scoring listed apart).
- New services: `services/wildcard_picks.py` (submit, check) and `services/wildcard_board.py` (the week's `wildcard` block, the season).
- `services/research.py`: `Research.company` (industry and market cap from the cached profile). `services/running.py`: `_row` renamed `live_row` so the Wildcard's running picks get a return so far. `services/wildcard.py`: `Seen` (what a pick was checked against).
- Week views (`/weeks/current`, `/weeks/{id}`, `/weeks/running`) gain a `wildcard` block: status, rule, picks with wager, what was seen, entered / why not, official return, place and points; `/weeks/running` also each pick's return so far.
- Tests: 590 passing with Postgres (16 new, `tests/integration/test_wildcard_api.py`): the 5-week history with Wildcards gives hand-checked season tables for 2026 and 2027 (a week still scoring left out), week views, standings identical with and without Wildcards, every refusal, ticker rules with no Finnhub call, sector and market-cap checks from recorded profiles (saved, not re-asked on a wager change), Finnhub down or not set up, the picker's check, and the running week's returns so far. Every existing test passes unchanged.

**Parts touched:** backend/app (api/wildcard new, api/schemas, api/weeks, main, services/wildcard_picks new, services/wildcard_board new, services/wildcard, services/weeks, services/running, services/research), backend/tests/integration/test_wildcard_api.py new, context/ (WILDCARD_PLAN, PLAN, ARCHITECTURE, README, CHANGELOG). Core for Cole's review: none (no domain, models or migration changes).

## 2026-12-18 — The Wildcard WC1: backend core (branch wildcard-wc1)

**What:** Phase WC1 of context/WILDCARD_PLAN.md (plan merged in PR #32). The Wildcard's tables, its weekly rule draw, its scoring job and its points, all beside the game: lock, finalize, `week_results`, standings, portfolios and the Wheel are unchanged and never wait for it. No API or frontend yet (WC2, WC3).

- Migration `0008` + `db/models.py` (core, for Cole's review): `wildcard_rules`, `wildcard_picks` (wager CHECK 0–5, unique stock per week among Wildcards, refers to the week's rule), `wildcard_pick_history`.
- `domain/wildcard.py`: the restriction catalog (first letter and length need 150 allowed stocks; sector and market-cap rules only with a Finnhub key), the draw (never last week's kind) and `fits`. Sector groups are one constant, `SECTOR_GROUPS`, checked against 19 newly recorded Finnhub profiles; Real Estate fits no group (a choice made in the build; easy to change).
- `domain/wildcard_points.py`: Wildcard points (1st +wager, last −wager, middle 0, ties share the higher place), Regular points (+5/+3/+1, missed 0) and both season tables with shared ranks. Never added together.
- `services/wildcard.py`: jobs `draw_wildcard` (hourly at :05 and on worker start) and `score_wildcard` (hourly at :15 and on start), `reroll`, `rescore_all` (in `cli.py recompute`), `entries` and `week_points`.
- `services/fetching.py: price_needs`: running Wildcard stocks, fetched after everything the game needs; never held after their week. `services/live.py`: their live quotes.
- `cli.py`: `run draw_wildcard`, `run score_wildcard`, `wildcard reroll WEEK_ID`; `recompute` also rebuilds the Wildcard. `startup_check.py`: the missing-Finnhub warning also says the Wildcard draws ticker rules only (still a warning, never a refusal).
- `scripts/record_finnhub_fixtures.py`: 19 more profiles (about 45 requests in all).
- Tests: 574 passing with Postgres (360 unit). New: 56 unit (draw, floor, `fits` per kind incl. BRK-B and every recorded profile, every points case) and 24 integration (the full week lock → draw → picks → finalize → score with hand-checked points; `week_results` unchanged and recompute unchanged with the Wildcard removed; finalize goes final with a Wildcard price missing; no Finnhub key → ticker rule; missed regular pick, void week, one entrant, stopped stocks; recompute; price order; re-roll and CLI; reruns change nothing); migration test covers 0008.

**Parts touched:** backend/app (domain/wildcard new, domain/wildcard_points new, services/wildcard new, db/models, db/repositories, services/fetching, services/live, jobs/runner, jobs/worker, cli, startup_check), backend/migrations/versions/0008 new, backend/scripts/record_finnhub_fixtures.py, backend/tests (unit/domain/test_wildcard_rules new, test_wildcard_points new, integration/test_wildcard_jobs new, test_migrations; fixtures/finnhub 19 new profiles), context/ (WILDCARD_PLAN, PLAN, ARCHITECTURE, README, CHANGELOG). Core for Cole's review: domain/, db/models, migrations/.

## 2026-12-18 — Plan: the Wildcard — plan approved; nothing built (branch wildcard-plan)

**What:** New plan context/WILDCARD_PLAN.md (WC-D1–WC-D21, phases WC1–WC3), approved by Cole 2026-12-18. The 2026-12-17 draft made season points the headline of Standings and had finalize wait for Wildcard prices; revision 2 makes the Wildcard an optional side game: its own page and season table, Standings and finalize unchanged, its own draw and scoring jobs, Finnhub only for sector and market-cap rules (no key → ticker rules only), Wildcard and Regular points never added together. Cole took the recommended answers to the open questions: a Wildcard needs a regular pick, a void week has no Wildcard, no combined total, a 0 wager still takes a place, wagers stay visible and editable until the lock. Docs only; no code changes.

**Parts touched:** context/ (WILDCARD_PLAN new, PLAN, README, CHANGELOG).

## 2026-12-17 — Docs: last deploy is PR #29 (branch docs-deployed-pr29)

**What:** PLAN's handoff said the last deploy was PR #21. Checked the server on 2026-12-17: its checkout is at #29 (`4af75a2`), api and worker were rebuilt right after #29 merged, the database is at migration 0007 and /health is ok. The handoff now says #29. Docs only; no code changes.

**Parts touched:** context/ (PLAN, CHANGELOG).

## 2026-12-17 — Docs: the Wheel W4 marked done (branch docs-wheel-w4-done)

**What:** W4 was merged by Cole in PR #29 on 2026-12-04, but the docs still said "built, waiting for Cole". README and WHEEL_PLAN now show W1–W4 done (PRs #26–#29); PLAN's handoff notes the Wheel is done and on main. Docs only; no code changes.

**Parts touched:** context/ (README, WHEEL_PLAN, PLAN, CHANGELOG).

## 2026-12-04 — The Wheel W4: its own page and a slot machine (branch wheel-w4)

**What:** Cole asked for a casino slot machine on the Wheel's page that lands on the week's stock and can pull a random stock with details (decisions W-D12–W-D15 in context/WHEEL_PLAN.md). Nothing in the game changes; a pull is never stored.

- Backend: `services/wheel_machine.py` (new) and `GET /wheel/pull` (a random stock from the Wheel's pool, with who already picked it this week) and `GET /wheel/reel` (tickers for the reels), both no-store, no provider calls.
- Roulette (Cole asked after seeing the slots): a Slots / Roulette switch on the page, remembered per device. The wheel turns, the ball runs the other way, drops into a pocket (no stock names on the pockets) and the stock pops up in the hub. New tokens `--roulette-red`, `--roulette-black`, `--roulette-rim`.
- Frontend: page `/wheel` with the slot machine (three reels that blur, stop one by one onto the stock, chasing lights, a lever from tablet width), the stock's details (Research overview + this week's return so far), "vs the Wheel" and its portfolio. Nav: "The Wheel" in the side nav and tablet bar, a top-bar link on phones. Portfolios' "The Wheel" tab is gone (`?show=wheel` redirects to `/wheel`; Players compared links there). This week's Wheel card and Rules link to it.
- New tokens `--jackpot` / `--jackpot-soft` (lights, payline, knob; decoration only). `Icons.wheel` in components/ui (WheelAvatar uses it). `.slot*`, `.kv-grid.two` styles.
- Tests: backend 492 passing (5 new: pool coverage and no stopped stock, taken_by, no-store and nothing stored, empty pool, reel sample and cap); frontend 44 (6 new: reel strips; the ball stopping over its pocket after the wheel and ball turn). Screens checked against a mock API, at rest and mid-spin, 390 and 1280 px, light and dark.

**Parts touched:** backend/app (services/wheel_machine new, api/wheel), backend/tests/integration/test_wheel_machine_api.py new, frontend/src (App, api/types, api/hooks, components/SlotMachine new, components/RouletteWheel new, components/WheelParts, components/ui (Icons.wheel), lib/slot new, screens/Wheel new, Portfolios, ThisWeek, Standings (VsWheel exported), Rules, styles/tokens.css, styles/app.css), frontend/tests/slot.test.ts new, context/ (WHEEL_PLAN, DESIGN, PLAN, ARCHITECTURE, README, CHANGELOG). Core for Cole's review: styles, components/ui, api/.

## 2026-12-04 — The Wheel W3: frontend basics (branch wheel-w3)

**What:** Phase W3 of context/WHEEL_PLAN.md (W2 merged by Cole in PR #27). Frontend only; no backend, API or dependency changes. Every return and every beat / lost / tied comes from the API; the one thing worked out in the browser is This week's provisional Ahead / Behind / Level (the two returns so far, compared at the API's 8 places).

- This week: a Wheel card (its stock, "1 of N stocks", return so far, each player ahead / behind / level, next spin; "Spins …" before the first lock).
- Standings: a "vs the Wheel" card above the Overall and Monthly tables (beat–lost–tied, edge, sums, weeks not compared); a dashed reference line with the Wheel's sum under the Sum of % table; on Weekly, a "Lost to the Wheel" tag and a reference line with its stock and return.
- History: the Wheel as a dashed tick per week on the dot plot; "who lost to the Wheel" in each week's row. Week detail: the tag on results and a "The Wheel" card.
- Portfolios: a "The Wheel" tab after Shared (`?show=wheel` or `?show=shared` opens one first). Rules: a "The Wheel" section.
- New: `src/lib/wheel.ts` (`WHEEL_NAME`, `WHEEL_REF`, display helpers), `src/components/WheelParts.tsx`, token `--wheel`, `.avatar.wheel` / `.wheel-tick` / `.wheel-ref` / `.vs-list` styles, `useWheelScoreboard` / `useWheelPortfolio`, the Wheel's response types. `WeeklyDots` takes an optional per-week reference mark.
- Tests: frontend 38 passing (4 new: pool text, record, ahead/behind at 8 places, History's line, not-compared text); `npm run build` passes. Screens checked against a mock API with a spun, scored, no-spin and running Wheel at 375/390 px and 1280 px, light and dark.

**Parts touched:** frontend/src (api/types, api/hooks, styles/tokens.css, styles/app.css, lib/wheel new, components/WheelParts new, components/charts/WeeklyDots, screens/ThisWeek, Standings, History, WeekDetail, Portfolios, Rules), frontend/tests/wheel.test.ts new, context/ (WHEEL_PLAN, DESIGN, PLAN, README, CHANGELOG). Core for Cole's review: styles/tokens.css, styles/app.css, api/ (types and hooks only added to).

## 2026-12-04 — The Wheel W2: API, "vs the Wheel" scoreboard, its portfolio (branch wheel-w2)

**What:** Phase W2 of context/WHEEL_PLAN.md (W1 merged by Cole in PR #26). Read-only, computed on request; no new tables, settings or dependencies; existing response fields unchanged.

- Week views (`/weeks/current`, `/weeks/{id}`, `/weeks/running`, `/standings/weekly/{id}`) get a `wheel` block: status (waiting / spun / sat_out / no_spin), ticker, pool size, spun at, official return once scored; the running week adds its return so far.
- Weekly standings: each result gets `vs_wheel` (beat / lost / tied; null when not compared). Winners unchanged.
- New router `api/wheel.py`: `GET /wheel/scoreboard?scope=overall|YYYY-MM` (per player: weeks, beat/lost/tied, sum of %, the Wheel's sum over the same weeks, edge; weeks at least one of us beat it and weeks it beat all of us; weeks not compared and why) and `GET /wheel/portfolio` ($1 per spin, held or cash; never in Shared).
- `domain/wheel.py`: pure `versus` and `scoreboard`. `services/wheel_board.py` (new). `services/valuation.py`: values any position with `key`, `legs`, `bought_on` (picks unchanged). `services/running.py`: a row without a participant for the Wheel.
- Tests: backend 487 passing (16 new: pure scoreboard incl. ties, void, no result, a player not yet playing; the 5-week history with the Wheel: overall and monthly scoreboards, not-compared reasons, vs_wheel incl. a missed pick, waiting → running return so far, portfolio with a stopped stock as cash, the Wheel absent from Shared and standings). Frontend build unchanged.

**Parts touched:** backend/app (domain/wheel, services/wheel_board new, services/valuation, services/running, services/weeks, services/standings, api/schemas, api/weeks, api/standings, api/wheel new, main), backend/tests (unit/domain/test_wheel_versus new, integration/test_wheel_api new), context/ (WHEEL_PLAN, PLAN, ARCHITECTURE, README, CHANGELOG).

## 2026-12-04 — The Wheel W1: spin, results and prices (branch wheel-w1)

**What:** Phase W1 of context/WHEEL_PLAN.md (decisions W-D1–W-D11, approved by Cole). The Wheel spins a random stock for every locked week and gets its own weekly return; the game's results never change.

- New fact table `wheel_picks` (migration 0007, core): week, stock, pool size, tries, spun time; plus derived start/end price and return (NULL until scored).
- `domain/wheel.py` (pure): `spin(pool, rng)`.
- `services/wheel.py`: `spin_due_weeks` (pool = every pickable stock minus the week's picks; the drawn stock must have traded on each of the 5 trading days before the lock day, one Tiingo request, else draw again, at most 5 per run), `spin_by_hand`, `score_wheel` (only once the game's week is final or void; the game never waits), `rescore_all`.
- New jobs `spin_wheel` (hourly at :05) and `score_wheel` (hourly at :10), both also run on worker start. CLI: `spin WEEK_ID`; `recompute` also rebuilds the Wheel.
- The Wheel's stocks join `price_needs` (running, then held forever) and live quotes. Cost: one more stock a week, at most 5 extra requests per spin.
- Week 1: deployed before it goes final (Mon Dec 14, 7:00 PM ET), the job spins it on its own; after that, `cli.py spin 1`.
- Tests: 471 passing (25 new: spin fairness, check window incl. Thanksgiving week, pool, retries, give-up, provider errors, scoring incl. split, stopped mid-week, stopped before the week, void, missing price, rescore, CLI). The full fake week now includes the Wheel, with the players' results unchanged.

**Parts touched:** backend/app (db/models, db/repositories, domain/wheel new, services/wheel new, services/fetching, services/live, jobs/runner, jobs/worker, cli), backend/migrations (0007 new), backend/tests (unit/domain/test_wheel_spin new, integration/test_wheel_jobs new, integration/test_jobs_full_week, integration/test_migrations), context/ (WHEEL_PLAN, ARCHITECTURE, README, CHANGELOG).

## 2026-12-04 — Plan: the Wheel, a random-stock benchmark (branch docs-market-strip-done)

**What:** Cole asked to plan a weekly random stock pick, to answer "are we better than random?". New context/WHEEL_PLAN.md: three phases (W1 spin, the Wheel's results and prices; W2 API and a "vs the Wheel" scoreboard; W3 frontend basics). Cole confirmed W-D1–W-D8: a benchmark that never wins or ranks, but each player's beat/lost/tied vs it is tracked; spins right after the lock from any stock the players can pick, minus the week's picks; missed-pick penalty and void weeks unchanged; a stopped stock stays cash; no spin = sits the week out; starts with week 1. Then W-D9–W-D11: its own table `wheel_picks` (not a participant row), its own $1-per-spin portfolio (not in Shared), named "The Wheel" with the site's display name changeable later. Plan approved; nothing built.

**Parts touched:** context/ (WHEEL_PLAN new, PLAN decisions table, README, CHANGELOG).

## 2026-12-04 — Docs: market strip live (branch docs-market-strip-done)

**What:** PR #25 merged and deployed by Cole; `deploy/release.sh --check` confirms the server runs it. RESEARCH_PLAN marks the market strip done and D12 shipped.

**Parts touched:** context/ (RESEARCH_PLAN, CHANGELOG).

## 2026-12-04 — Market strip: S&P 500, Dow, Nasdaq, crude oil (branch market-strip)

**What:** Cole asked for index updates at the top of the site, like the Wall Street Journal's markets bar, without straining the APIs. The free Finnhub key can't quote the indices or oil futures (checked: `^GSPC`/`^DJI`/`^IXIC` need a subscription, `CL=F` answers zeros), so Cole chose ETFs with the % change first and live ticks (new decision D12 in RESEARCH_PLAN).

- Backend: `GET /research/indexes` returns SPY, DIA, QQQ and USO quotes from the existing 1-minute quote cache: at most 4 Finnhub calls a minute for the whole site, shared with stock pages. One ETF failing shows empty; all failing is the usual 503. No new settings, tables or dependencies.
- Frontend: `MarketStrip` on every page (under the top bar; beside the side nav on desktop): label, today's change, the ETF and its price. It scrolls slowly as a ticker (Cole asked, so nothing is cut off), fades at the edges, loops without a gap, pauses on hover or focus, and stands still under reduced motion. Live trades over the existing `/research/live` stream (4 of 50 symbols) with a "Live" dot and a soft flash; otherwise "As of {time} ET". Asks the server once a minute only while the tab is visible; hidden when Research is off or fails. Each item opens the ETF's stock page.
- Tests: backend 446 passing (7 new: fields, the 1-minute cache, sharing with stock pages, one or all failing, no key, the endpoint). Four recorded quotes added (real responses from 2026-12-04) and to the fixture recorder. Frontend 34; `npm run build` passes.
- Checked in headless Chromium at 375, 820, 1280 and 1920 px, light and dark (and reduced motion: still, one copy), on the local stack with live Finnhub data: all four showed their change, the "Live" dot came on with trades, and clicking S&P 500 opened SPY's page.

**Parts touched:** backend/app (services/research, api/research), backend/scripts/record_finnhub_fixtures.py, backend/tests (unit/services/test_research, integration/test_research_api, 4 fixtures), frontend/src (api/research, components/MarketStrip new, App.tsx, styles/app.css), context/ (RESEARCH_PLAN, ARCHITECTURE, DESIGN, README, CHANGELOG).

## 2026-12-04 — UI polish pass and dark mode (branch ui-polish)

**What:** Cole's brief: keep the calm look, add depth, motion and small details ("90% calm, 10% delightful"). Frontend only; no new screens, cards, data or game logic. Details and the new tokens in context/DESIGN.md "Polish pass", which replaces two earlier design rules (cards strictly flat; Inter only).

- Depth: resting card shadow, 1px hover lift, hero-card accent glow, faint glow on the canvas, translucent blurred top bar / tab bar / modal backdrop.
- Interaction: button press scale, primary-button gradient, sliding pill in Tabs and segmented controls, nav icon chips with an accent active state, row hover wash, pulsing "Live" badge.
- Motion: staggered entrance per page, count-up hero numbers (`CountUp`, `lib/motion.ts`), charts that draw in, modal and toast transitions, shimmer skeletons. All off under reduced motion.
- Type: heavier, larger page titles and hero numbers; system monospace for tickers and countdowns.
- Empty states get a small icon mark. `Modal` renders through a portal (a lifted card would otherwise trap it).
- **Dark mode** (Cole asked after testing the polish; it was out of scope for v1): every color token is now `light-dark(light, dark)`. By default it follows the device; a System / Light / Dark switch (side nav on desktop, top bar on tablet and phone) pins one, saved in the browser. An inline script in index.html applies the choice before first paint (no white flash) and sets the phone status-bar color. Company logos keep a light tile. Dark contrast checked: all text 6.4:1 or better; player colors unchanged. Details in context/DESIGN.md "Dark mode".
- Tests: frontend 34 (2 new for the tween math, 2 for the theme choice). `npm run build` passes.
- Checked in headless Chromium (Playwright) at 375 px and 1280 px on the local stack: This week, Standings, Portfolios, Research, a stock page (AAPL, live data) and Calendar, in light, and This week, Portfolios, History and AAPL in dark. The switch cycled System → Light → Dark → System with the page and status-bar colors following, and Light survived a reload.

**Parts touched:** frontend/index.html, frontend/src (styles/tokens.css, styles/app.css, components/ui, components/charts/LiveBars, WeeklyDots, ResearchCharts, lib/motion new, lib/theme new, App.tsx, screens/ThisWeek, Portfolios, research/Stock), frontend/tests (motion, theme), context/ (DESIGN, CHANGELOG). No backend changes.

## 2026-12-04 — Docs and cleanup after R7 (branch docs-cleanup)

**What:** Cole paused development; the docs now say where everything stands, and deploys now check who merged what. No app code changes.

- RESEARCH_PLAN: R7 done (PR #21, deployed); D11 shipped with it; no Research work in progress.
- PLAN.md: the handoff says the frontend and Research are live and nothing is in progress; Aditya's email is still the server's placeholder (he can't sign in yet); an R7 decision row.
- HOW_IT_WORKS and CONTRIBUTING: Research explained for Jon and Aditya (what it is, where its code goes, their own optional Finnhub key).
- context/README: Research no longer "draft"; recording Finnhub fixtures; the Finnhub key note. DEPLOY: post-update checks, Research log lines.
- Checked: server on PR #21, api/db/worker up, health ok, last night's backup copied to Google Drive, live trades reach the server, `/research/live` refuses requests without Access. Local stack rebuilt and healthy.
- Deploys go through `deploy/release.sh` (Cole's choice over GitHub Pro): from the Mac, it checks with `gh` that every commit the server doesn't have is the squash merge of a PR merged by Cole, refuses otherwise, then moves the server to exactly that commit and waits for /health. `--check` only checks. DEPLOY.md "Updating" and CONTRIBUTING's "Cole's part" now use it. Tested: R4..R7 all ok; a commit that never went through a PR refused.
- Players: Aditya's real email set in the server `.env` (backup `.env.bak-20261204` beside it) and the api restarted, which updated participant 3; Aditya invited to the repo (write). His email still has to be added to the Access policy by Cole.
- Cleanup: deleted 16 merged local branches and the merged remote `phase-9-golive` (PR #11); an accidental paste of CONTRIBUTING.md text into HOW_IT_WORKS.md's first section was stashed (`git stash list`), not committed.

**Parts touched:** deploy/release.sh (new), context/ (RESEARCH_PLAN, PLAN, HOW_IT_WORKS, README, DEPLOY, CHANGELOG), CONTRIBUTING.md.

## 2026-12-04 — Research R7: financials, insider sentiment, live prices, links from Portfolios and Standings (branch research-more)

**What:** The three remaining ideas, in one merge as Cole asked (context/RESEARCH_PLAN.md R7).

- **Financials card** on the stock page: the last 4 annual reports (revenue and its growth, net income and its growth, gross, operating and net margin, diluted EPS, operating cash flow, capital spending, free cash flow), one pill tab per fiscal year, and revenue by year as columns. Backend `GET /research/stocks/{ticker}/financials` (Finnhub reported financials, cached 24 h, US-dollar 10-K/20-F/40-F only).
- **Insider sentiment** at the top of the Insiders card: monthly buying vs selling over 12 months (MSPR, fixed −100..100 scale) and the net shares. Backend `GET /research/stocks/{ticker}/insider-sentiment`.
- **Live prices:** the stock page's price and the watchlist move with live trades during market hours ("Live" badge; "Last trade" time). Backend: one Finnhub websocket per process (`services/research_live.py`), relayed by `GET /research/live` as Server-Sent Events. The websocket needs the key in its URL (Finnhub refuses the header); it's never logged (new decision D11, needs Cole's OK).
- **Links:** Portfolios holdings and Standings' weekly results open the stock page (frozen holdings and missed picks don't). `stockHref` moved to `lib/research.ts`.
- **Fix:** Finnhub's SEC-based endpoints (filings, insider trades, sentiment, financials) got `BRK.B` and answered empty; they now get `BRK-B`.
- New dependency: `websockets` (it was already installed through `uvicorn[standard]`; now listed directly). `ColumnBars` generalizes the EPS column chart. Fixture recorder: two new fixtures, and it can record named files only.
- Tests: backend 439 passing (21 new: sentiment, financials, symbol forms, the websocket hub against a fake socket, the event stream); frontend 30 (6 new).
- Checked on the local stack with live Finnhub data in headless Chrome at 375 px and 1280 px: AAPL's Financials and insider chart, live price with the badge, watchlist "Live · 3 of 25"; Portfolios and Standings links with sample data served to the browser. `curl -N /api/v1/research/live?tickers=AAPL,JPM` streamed trades about once a second. No BRK-B trades came over the websocket in either symbol form, so class shares show the quote.

**Parts touched:** backend/app (providers/finnhub, services/research, services/research_live new, api/research), backend/pyproject.toml + uv.lock, backend/scripts/record_finnhub_fixtures.py, backend/tests (+2 fixtures), frontend/src (api/research, lib/research, components/charts/ResearchCharts, screens/research/Stock, screens/research/ResearchHome, screens/Portfolios, screens/Standings, screens/ThisWeek), frontend/tests, context/ (RESEARCH_PLAN, ARCHITECTURE, DESIGN, CHANGELOG).

## 2026-12-04 — Research R6: pick from your watchlist (branch research-watchlist-picks)

**What:** Cole's pick for the next phase (context/RESEARCH_PLAN.md R6). Frontend only.

- This week's pick form lists your watchlist as one-tap buttons, with "Earnings Thu" when a stock reports during the week being picked for. A tap fills the ticker box; the allowed check, hint and Submit work as before.
- Stocks another player picked, and your current pick, are greyed out. An empty watchlist shows a line pointing to Research.
- Plan: R5 marked done; R6 added.
- Checked in headless Chrome at 375 px and 1280 px with a sample watchlist on the local stack (and Jon's pick and an earnings date served to the browser): tapping NVDA filled the box and showed "allowed · Reports earnings Wed, Dec 9, after the close"; TSLA (Jon's) was disabled.

**Parts touched:** frontend/src/screens/ThisWeek.tsx, context/ (RESEARCH_PLAN, DESIGN, CHANGELOG). No backend changes.

## 2026-12-04 — Research R5: watchlist per player (branch research-watchlist)

**What:** Each player's own watchlist (context/RESEARCH_PLAN.md R5, approved by Cole).

- New table `watchlist_items` (migration 0006): participant, ticker, name, added_at; primary key (participant, ticker). Not a game fact; the game never reads it.
- `GET /research/watchlist` (your own, newest first), `PUT /research/watchlist/{ticker}` (adding twice is fine), `DELETE /research/watchlist/{ticker}` (204; removing one not there is fine). At most 25: 409 `watchlist_full`. None of them calls Finnhub, so it works without a key. 5 new tests plus the migration steps.
- Stock page: a Watch / Watching button in the header. `/research`: "Your watchlist" with price, today's change and the earnings badge for this game week; Recently viewed moves below.
- `api/client.ts`: a 204 reply now returns null (it tried to read JSON from the empty body).
- Tests: backend 418 passing; frontend 24 (2 new for the client).
- Checked in headless Chrome at 375 px and 1280 px on the local stack with live Finnhub data: added MSFT from its page, removed NVDA, the list showed prices.

**Parts touched:** backend/app (db/models, db/repositories, services/research, api/research), backend/migrations (0006), backend/tests, frontend/src (api/client, api/research, lib/format, screens/research/Stock, screens/research/ResearchHome), frontend/tests, context/ (PLAN decisions, ARCHITECTURE, DESIGN, RESEARCH_PLAN, CHANGELOG).

## 2026-12-04 — Research R4: links from the game into Research (branch research-game-links)

**What:** The first Research change to game screens (context/RESEARCH_PLAN.md R4, approved by Cole). Display only: no game rules, endpoints or tables changed.

- This week: rows in Picks and Running now open the pick's stock page; your pick shows "Research AVGO".
- A History week's page: result and pick rows open the stock page.
- Earnings badge ("Earnings Thu") on a pick whose company reports during its week, on This week. Counted only between the first day's open and the last day's close, the prices the week uses (a report before the first open or after the last close doesn't count). Your pick and the pick form's hint say it in words. If Research is off or Finnhub fails, nothing shows.
- Plan: R4 and R5 (watchlist) added to RESEARCH_PLAN.md; R3 marked done; the price chart stays out (Cole).
- New: `useWeekEarnings` (api/research), `movesWeek` and `weekdayShort` (lib/research), `EarningsBadge` and `earningsNote` (screens/research/parts), `.text-link`. Tests: 2 new frontend (22 in all).
- Checked in headless Chrome at 375 px and 1280 px with sample weeks and earnings served to the browser (the local database has no picks); clicking a pick opens its stock page.

**Parts touched:** frontend/src (screens/ThisWeek, screens/WeekDetail, api/research, lib/research, screens/research/parts, styles/app.css), frontend/tests, context/ (RESEARCH_PLAN, DESIGN, ARCHITECTURE, CHANGELOG). No backend changes.

## 2026-12-04 — Research R3: Market and Calendar tabs (branch research-market-calendar)

**What:** The last two Research tabs (context/RESEARCH_PLAN.md R3, context/DESIGN.md "Research section").

- `/research/market`: US market status (Open, Pre-market, After hours, Closed, Holiday) and the top 20 headlines.
- `/research/calendar`: Earnings | IPOs for This week, Next week and Week after. Earnings are allowed stocks only, grouped by day and then before the open / during the day / after the close, each row linking to the stock page with its EPS and revenue estimates. Shows "Running now" / "Picks open" on the matching game week.
- Backend: `GET /research/calendar/weeks`, the game week containing today (ET) and the two after it, as Tue..Mon spans from `domain/calendar`. Needs no key or database. 3 new tests.
- Nav: Market and Calendar in the desktop Research group (with two new icons); Stocks / Market / Calendar pills at the top of the Research pages below 1024 px. Stocks is lit on stock pages only.
- Shared bits moved to `screens/research/parts.tsx` (`NewsRow`, `linkable`, `ResearchTabs`); the stock page's news card uses them. "Show all" no longer stretches inside a column.
- DEPLOY.md: `FINNHUB_API_KEY` in the server `.env` table, and how to add it to a running server.
- Tests: 3 frontend (research tab from the path, market status words, earnings grouping); 20 frontend in all. Backend 413 passing.
- Checked in headless Chrome at 375 px and 1280 px against the local stack with live Finnhub data (market, IPOs). The local database has 9 stocks and none report in these three weeks, so the filled-in earnings layout was checked with the recorded fixture served to the browser.

**Parts touched:** backend/app (services/research, api/research), backend/tests, frontend/src (App, api/research, components/ui icons, lib/research, screens/research: Market and Calendar new, parts, ResearchHome, Stock, styles/app.css), frontend/tests, context/ (DEPLOY, DESIGN, ARCHITECTURE, RESEARCH_PLAN, CHANGELOG).

## 2026-12-04 — Research R2: Stocks tab (branch research-stocks)

**What:** The Research section's first screens (context/RESEARCH_PLAN.md R2, context/DESIGN.md "Research section").

- Nav: Research group on desktop, Research in the tablet top bar, a fifth phone tab.
- `/research`: search (allowed stocks, with Finnhub name matches) and the shared recently viewed list.
- `/research/:ticker`: header with the Allowed badge, key stats with the 52-week range and quarterly EPS, analysts and earnings (with a flag when the next report falls in the running week or the week being picked for), news, similar companies, insider trades, SEC filings. Each card loads, fails and retries on its own; out-of-date answers are badged; opening a page records it in the shared recent list.
- An unknown ticker shows "We couldn't find that stock." and makes no other Finnhub calls.
- New: `src/api/research.ts` (types + hooks), `src/lib/research.ts`, research formatters in `src/lib/format.ts`, `components/charts/ResearchCharts.tsx`, `screens/research/`, a research block in `app.css`, the search icon. Tests: `tests/research.test.ts` (11).
- Checked in headless Chrome at 375 px and 1280 px against the local stack with live Finnhub data (AAPL, NVDA, MSFT, an unknown ticker); This week and Standings unchanged.

**Parts touched:** frontend/src (App, api/research new, components/ui icons, components/charts/ResearchCharts new, screens/research new, lib/format, lib/research new, styles/app.css), frontend/tests, context/ (DESIGN, RESEARCH_PLAN, CHANGELOG). No backend changes.

## 2026-12-04 — Research R1: Finnhub client + research API (branch research)

**What:** The backend of a Research section apart from the game (context/RESEARCH_PLAN.md, approved by Cole with allowed-only earnings and a shared recently viewed list).

- `FINNHUB_API_KEY` (optional): without it Research answers 503 `research_not_configured`; prod start only warns.
- `providers/finnhub.py`: Finnhub client (key in a header, Decimal JSON, 30 s timeout) with its own limiter (50 a minute, 20 a second).
- `services/research.py`: one function per section, in-memory TTL cache, stale answers when Finnhub fails; percentages → fractions, market cap → dollars, times in ET.
- `api/research.py`: `/api/v1/research/` search, recent (GET/POST), stocks/{ticker} (+ stats, analysts, news, peers, insiders, filings), market, calendar/earnings (allowed stocks only), calendar/ipo.
- New table `research_views` (migration 0005): shared recently viewed, one row per ticker. Not a game fact.
- Recorded Finnhub fixtures and `scripts/record_finnhub_fixtures.py`; 58 new tests (unit + integration).
- Found: `securities.name` is empty for every stock (Tiingo's list has no names). Cole chose option A: under 5 local hits, search adds Finnhub name matches (`/search`, cached 24 h), allowed stocks only; search still works if Finnhub is down.

**Parts touched:** backend/app (config, startup_check, providers/finnhub, services/research, services/errors, api/research, api/errors, main, db/models, db/repositories), backend/migrations (0005), backend/tests, backend/scripts, .env.example, context/ (RESEARCH_PLAN new, PLAN decisions, ARCHITECTURE, README, CHANGELOG).

## 2026-12-04 — How it works guide (branch how-it-works)

**What:** `context/HOW_IT_WORKS.md`, a short, plain tour for Jon and Aditya: the game, the big picture (api, worker, db, Cloudflare, Tiingo), a folder map, how one click travels through the code, "where does my change go", a start-to-finish feature recipe (service → api → test → hook → screen, with loading/error/empty/data states), the rules that matter, how to check your work, and a glossary. CONTRIBUTING now covers Aditya too and points to it.

**Parts touched:** context/HOW_IT_WORKS.md (new), CONTRIBUTING.md, context/ (README, CHANGELOG). No code changes.

## 2026-12-03 — Frontend: empty states instead of errors (branch frontend-empty-states)

**What:** Every screen checked at 375 px and 1280 px in four states (no weeks; week 1 open with no picks, the live site today; picks locked; a week running before any prices). Nothing showed an error, but several "no data yet" states looked like one. Now they say so in plain words:

- Portfolios: "Nothing invested yet" / "Not priced yet" instead of $0.00 and 0.00%; "Players compared" says there's nothing to compare until the first picks are priced; the holdings count includes positions still waiting for prices.
- This week and Week detail: before picks lock, a player without a pick shows a grey "No pick yet" (the orange "Missing" only appears after the lock, with "Missed: counts as the week's worst return"). Week detail says "Locked" for a past lock time.
- History: the weekly-returns card says the chart starts once the first week's results are in.
- Error notes: a 404/409 answer (no such week, results not final, prices pending) reads as plain text with the server's reason, not "Couldn't load."; other failures show a known message or "Couldn't load this. Try again in a minute." with Retry.

- **Bug fix:** leaving This week for any other tab crashed the app ("l is not a function"). Two effects returned a value (`useEffect(() => setServerError(null))` in ThisWeek, `useEffect(() => window.scrollTo(0, 0))` in App) and React called it as a clean-up on unmount. Both now have block bodies. Checked by clicking through every tab (and back) at 375 px and 1280 px. This bug is on the live site until this branch is deployed.

**Parts touched:** frontend/src (App; screens: ThisWeek, WeekDetail, Portfolios, History; components/ui ErrorNote; lib/format messages), context/CHANGELOG. No backend changes.

## 2026-12-03 — Contributor guide (branch contributor-guide)

**What:** `CONTRIBUTING.md`: plain steps for Jon (or any new contributor) to see the site, set up a local copy, add a feature with Claude, test it and open a pull request; plus Cole's review, merge and deploy steps. RULES: contributors never push to `main`; only Cole updates the server. context/README links the guide.

**Parts touched:** CONTRIBUTING.md (new), context/ (RULES, README, CHANGELOG). No code changes.

## 2026-12-03 — Frontend quick v1 (branch frontend-v1)

**What:** A phone-first web app on top of /api/v1, built from context/DESIGN.md as one quick v1 (Cole's request: take liberties, keep it working with the build). Served by the api container at /, behind the same Cloudflare Access login.

- `frontend/` (new): React 19 + Vite 8 + TypeScript 7 (strict), React Router 8, TanStack Query, Inter. Screens: This week (pick card with live ticker check, submit/change, lock countdown; next week's picks; running week with live bars), Standings (weekly/monthly/overall × sum/wins/picks value), Portfolios (personal/shared, holdings, frozen/rolling, roll-over modal, players compared), History (weekly-returns dot plot, weeks list), Week detail, Rules.
- Backend: `GET /api/v1/me` (`api/me.py`); `GET /api/v1/weeks/running` (`services/running.py`, `api/weeks.py`): the week in play with each pick's return so far (display only); `api/frontend.py`: serves the built app with an index.html fallback, JSON 404s kept under /api/. `api/errors.py`: `http_error` made public for it.
- Build: `backend/Dockerfile` gets a Node stage that builds the frontend; `docker-compose.yml` passes `frontend/` as a build context to api and worker. CI: a `frontend` job (npm ci, typecheck + build, Vitest).
- context/DESIGN.md (the spec, plus "Quick v1 build": what was built and every deviation), README (frontend commands), ARCHITECTURE, PLAN (decision row).
- Tests: backend 351 passed (12 new: `test_running_week_api.py`, `test_frontend_serving.py`); frontend 6 (formatting). Checked by hand on a throwaway demo database (4 final weeks, 1 running, 1 open, fake prices): every screen at 375 px and 1280 px with no horizontal overflow and no console errors; the pick flow in a browser (SPY refused, NVDA saved, toast, API shows the change).

**Parts touched:** frontend/ (new), backend/app/api/ (me, frontend — new; weeks, errors), backend/app/services/running.py (new), backend/app/main.py, backend/Dockerfile, backend/.dockerignore, backend/tests/ (2 new files), docker-compose.yml, .github/workflows/ci.yml, .gitignore, context/ (DESIGN — new; README, ARCHITECTURE, PLAN, CHANGELOG). No core files (domain/, models, migrations, config.py) changed.

## 2026-12-03 — Phase 9 done; game live (branch phase-9-done)

**What:** Phase 9 confirmed by Cole. Signed in from his phone, `GET /api/v1/participants` returned 200 (the api verified a real Access JWT). Week 1 opened on the server: held Tue Dec 8 – Mon Dec 14, picks lock Mon Dec 7, 4:00 PM ET (6,262 allowed tickers loaded). The Access session was raised from 1 week to 1 month at Cole's request.

**Still open:** Aditya's email (Access policy + server `.env`).

**Parts touched:** context/ (PLAN, DEPLOY, CHANGELOG). No code changes.

## 2026-12-03 — Phase 9: deployed to the L480 (branch phase-9-golive)

**What:** jongstocken runs on the L480 at https://jongstocken.com behind Cloudflare Access. Docs record how it was set up.

- Server: cloned to `~/docker/jongstocken` with a read-only deploy key; prod `.env` (new DB password, Tiingo, Access settings, `COMPOSE_FILE`); `docker compose up -d --build`: migrations to 0004, players seeded, worker scheduled. The `homelab` tunnel got the jongstocken.com ingress rule; DNS is a proxied CNAME to it.
- Cloudflare Access: One-time PIN login added and made the app's only method; reusable policy `jongstocken players` (Cole, Jon); 1-week sessions.
- Backups: rclone remote `gdrive` (drive.file); `jongstocken-backup.timer` enabled (08:00 UTC); first dump copied to Google Drive.
- Checked: every path redirects strangers to the Access login (`deploy/check_access.sh`); a forged email header is refused on the server; the api port is unreachable over Tailscale; /docs loads through Access.
- Docs: PLAN (status, handoff, decision on the login method), DEPLOY (Public DNS destination, login method, adding a player, rclone answers).

**Still open:** Aditya's email (Access policy + server `.env`); the first week (`open-first-week`).

**Parts touched:** context/ (PLAN, DEPLOY, CHANGELOG). No code changes.

## 2026-12-03 — Phase 9: deploy (branch phase-9-deploy)

**What:** Everything the repo needs to run on the L480 behind Cloudflare Tunnel + Access at jongstocken.com, and the runbook for the server steps.

- `api/access.py` (new): verifies Cloudflare Access's signed JWT (`Cf-Access-Jwt-Assertion`): RS256 against the team's published keys (cached, refetched on an unknown key), issuer, the app's AUD tag, expiry. `api/deps.py: current_player` takes the email from the token once `CF_ACCESS_TEAM_DOMAIN` and `CF_ACCESS_AUD` are set and ignores the plain email header; new error 401 `invalid_access_token`. Local dev without those settings works as before.
- `app/startup_check.py` (new): in prod the api (before migrations) and the worker refuse to start without the Access settings, `PRICE_PROVIDER=tiingo` and a Tiingo key; placeholder player emails log a warning.
- `docker-compose.prod.yml` (new): db publishes no port (the server's other Postgres holds 5432), api on 127.0.0.1 only, log rotation. The server's `.env` selects it with `COMPOSE_FILE`.
- `deploy/backup.sh` (new) + `deploy/systemd/jongstocken-backup.{service,timer}`: nightly pg_dump (custom format) to `~/jongstocken-backups`, 14 days kept, copied off the machine with rclone when `BACKUP_RCLONE_REMOTE` is set; 08:00 UTC. `deploy/check_access.sh HOST`: from outside, every path must redirect to the Access login.
- `context/DEPLOY.md` (new): buying jongstocken.com, the Access app and policy, deploy key + clone to `~/docker/jongstocken`, the prod `.env`, tunnel ingress + DNS record, the phase 9 checks, backups and restore, updates.
- Core change for Cole's review: `config.py` (`CF_ACCESS_TEAM_DOMAIN`, `CF_ACCESS_AUD`, `prod_problems`). New dependency: PyJWT[crypto] 2.15.
- Phase 8 marked Done in context/PLAN.md.
- Tests (21 new, 339 total): `tests/unit/test_access_jwt.py` (a local RSA key stands in for Cloudflare's: valid token; wrong app, wrong team, expired, no expiry, no email, wrong key, HMAC and unsigned tokens refused; a forged email header without a token refused; the token's email wins over the header; /health and /docs need no token) and `tests/unit/test_startup_check.py`.
- Checked by hand: the merged prod Compose config (api 127.0.0.1:8000, no db port); `backup.sh` against the local stack, restored into a scratch database (3 participants, schema 0004); the rebuilt image refuses `ENV=prod` without the settings and starts with them.

**Decisions (Cole, 2026-12-03):** verify the Access JWT (not just trust the header); use the server's existing cloudflared service; domain jongstocken.com; backups to a local folder plus an rclone copy.

**Parts touched:** backend/app/api/ (access — new; deps), backend/app/startup_check.py (new), backend/app/config.py (core), backend/app/jobs/worker.py, backend/Dockerfile, backend/pyproject.toml + uv.lock, backend/tests/unit/ (test_access_jwt, test_startup_check — new), docker-compose.prod.yml (new), deploy/ (new), .env.example, context/ (DEPLOY — new; PLAN, ARCHITECTURE, README, CHANGELOG).

## 2026-12-03 — Phase 8: standings + portfolios endpoints (branch phase-8-standings)

**What:** The rest of API v1: weekly, monthly and overall standings, personal and shared portfolios, and rollovers.

- Endpoints under `/api/v1`: `GET /standings/weekly/{week_id}`, `GET /standings/monthly/{yyyy-mm}`, `GET /standings/overall`, `GET /portfolios/{participant_id}`, `GET /portfolios/shared`, `POST /portfolios/{participant_id}/rollovers` (body `{"week_id": ..., "ticker": "..."}`).
- `services/valuation.py`: positions (pick + rollovers) valued from stored prices at one common close (`valued_as_of`), stepping back past any price not stored yet.
- `services/standings.py`: tables from `week_results`; picks value at month end (monthly) or now (overall); a missed pick's $1 credited via `missed_pick_penalty` on the stored returns.
- `services/portfolios.py`: personal ($1 per pick) and shared ($3 per pick); stopped stocks shown as cash; rollovers waiting for their open shown as `rolling`.
- `services/rollovers.py`: roll a frozen position into a new stock at the next market open; `fill_rollover_prices` (called by fetch_prices and reconcile) fills in the open once stored.
- Core change for Cole's review: `db/models.py` + migration `0004` (`rollovers.start_price` nullable). `db/repositories.py`: `add_rollover` price optional, `list_rollovers_without_price`.
- Phase 7 marked Done in context/PLAN.md.
- Tests (25 new, 318 total): `tests/integration/test_standings_portfolios_api.py` seeds a 5-week, 2-month history (a tie, a missed pick credited in the tied-worst pick, a void week, a week crossing months, a split, a stock that stops trading and is rolled over) and checks every weekly, monthly and overall table, both portfolios, waiting for a missing price, the rollover flow and its refusals, and `next_open_day` across holidays.

**Decision (Cole, 2026-12-03):** a rollover is saved when asked for with `start_price` NULL and bought at the next market open; fetch_prices fills the price in once that open is stored.

**Interpretations (no settled rule changed; flag if you disagree):**
- Everything in one response is valued at one close (`valued_as_of`): the latest trading day whose prices are all stored. Right after the close, until the 6:00 PM fetch, that is the day before; a stock that keeps failing holds it back until Cole renames or delists it (reconcile flags it).
- Standings count finalized weeks only; weekly standings for a week not yet final return 409 `week_not_final`. Monthly and overall list such weeks under `weeks_not_final`.
- Monthly picks value while the month is still running is measured at the latest stored close.
- A missed pick's credited $1 follows the credited pick, including any rollover its picker makes.
- Portfolios hold picks of running (locked) weeks too; until their first open is stored they are listed under `not_yet_priced` and left out of the totals. A pick whose stock stopped before its week is never in a portfolio.
- Any known player can view any portfolio; only the picker can roll their own position (403 `not_your_position`).
- New error codes: `week_not_final`, `invalid_month`, `prices_pending`, `not_your_position`, `position_not_found`, `position_not_frozen`, `rollover_conflict`.

**Parts touched:** backend/app/api/ (standings, portfolios — new), backend/app/main.py, backend/app/services/ (valuation, standings, portfolios, rollovers — new; fetching), backend/app/db/models.py + repositories.py (core), backend/migrations/versions/0004 (new, core), backend/tests/integration/ (test_standings_portfolios_api.py — new; test_migrations.py), context/ (PLAN, ARCHITECTURE, README, CHANGELOG).

## 2026-12-03 — Phase 7: jobs, worker and admin CLI (branch phase-7-jobs)

**What:** The scheduled jobs (snapshot_live, lock_week, fetch_prices, reconcile, finalize_week) in a new worker container, and Cole's admin CLI (open the first week, recompute, refetch, rename or delist a ticker).

- `services/lifecycle.py`: open the first week; lock due weeks and open the next (walks forward after downtime; skipped weeks finalize as void).
- `services/results.py`: finalize (from 7:00 PM ET on a week's last day; fetches missing prices first; waits while any is missing) and `recompute_all` (stored prices only; reports changed weeks).
- `services/fetching.py`: what the game holds (running picks first, then every held position and rollover), fetched in batches of at most 25 requests that stop at the rate cap; reconcile fills gaps and flags a stock whose last two trading days failed (no bar or Tiingo's stale volume-0 bar).
- `services/live.py`: live prices for running picks into `live_quotes`, market hours only.
- `services/admin.py`: rename (positions follow the stock) and delist (last trade date + final price; lists open-week picks that must be changed).
- `services/prices.py`: reads and fetches across a ticker's rename chain; ignores bars after a last trade date; `refetch_prices` overwrites stored bars.
- `jobs/runner.py` (one transaction per job), `jobs/worker.py` (APScheduler, America/New_York, catch-up on start), `app/cli.py` (with a dev-only `--now` to walk through a week by hand). `docker-compose.yml`: `worker` service (same image, no ports, waits for the api to be healthy). New dependency: APScheduler 3.11.
- Core changes for Cole's review: `db/models.py` + migration `0003` (`live_quotes` table); `domain/calendar.py` adds `last_closed_session` and `is_market_open`.
- Tests (31 new, 293 total): a frozen-time full week end to end (CLI opens the week, picks, lock, daily fetch + reconcile, live snapshot, finalize, recompute) with every job rerun at every step changing nothing and asking for no new prices; catch-up after downtime; batches and the rate cap; a stock that stops trading (stale bar → flag → delist → finalize at its last close); a pick whose stock stopped before its week (missed); a ticker rename mid-week; refetch + recompute; CLI errors and its dev-only `--now`; worker schedule; calendar helpers.

**Decisions (Cole, 2026-12-03):** live prices go in a new `live_quotes` table (display cache, never used for results); a pick whose stock stopped trading before its week and wasn't changed before the lock counts as missed.

**Interpretations (no settled rule changed; flag if you disagree):**
- The players expected to pick each week are the active participants (an inactive player isn't marked missing, including on recompute).
- Lock runs at 1:00 PM and 4:00 PM ET on weekdays (every NYSE close time) and acts on any week whose lock_at has passed, so a lock is never more than one scheduled run late.
- After the 6:00 PM fetch, held positions are refreshed in four more evening batches (7:30, 8:30, 9:30, 10:30 PM), about 125 stocks a night on the free tier.
- Flags aren't stored: reconcile logs them each day the condition holds, and `cli.py flags` shows them on demand.

**Parts touched:** backend/app/services/ (lifecycle, results, fetching, live, admin — new; prices, tickers), backend/app/jobs/ (new), backend/app/cli.py (new), backend/app/db/models.py + repositories.py, backend/migrations/versions/0003 (new, core), backend/app/domain/calendar.py (core), backend/scripts/dev_seed.py (docstring), backend/pyproject.toml + uv.lock, docker-compose.yml, backend/tests/, context/ (PLAN, ARCHITECTURE, README, CHANGELOG).

## 2026-12-03 — Phase 6: scoring (branch phase-6-scoring)

**What:** Pure scoring in `domain/`: weekly return, ties, missed pick = loss, position values, and the three monthly + overall metrics.

- `domain/scoring.py`: `pick_return` (raw open/close + split factors, never adjusted prices; stops at a stock's last trade date; `MissingPriceError` when a needed day isn't stored) and `score_week`.
- `domain/tie_rule.py`: `week_winners` (shared win). `domain/missed_pick_rule.py`: `missed_pick_penalty` (worst submitted return, can't win, $1 credited in the worst pick; nobody picked → void). One swappable function each.
- `domain/portfolio.py`: `position_value` for a $1 (or $3 shared) position across splits, a stock that stopped trading (cash), and rollovers.
- `domain/standings.py`: sum of weekly %, weekly wins (tiebreak sum), picks value vs dollars in, monthly and overall, with shared ranks for ties.
- Tests (59 new, 262 total), table-driven with hand-checked numbers: normal, loss, 2-for-1 split week, split on the first day, reverse split, rounding, a stock that stops trading mid-week, real NVDA 10-for-1 split (+11.412424%) and real TWTR last days (+2.480916%, stale bar ignored), Thanksgiving week, missing prices; every tie/miss/void combination; positions with splits, cash after a stop, rollovers; a 4-week, 2-month standings table incl. a void week and a missed pick.

**Interpretations (no settled rule changed; flag if you disagree):**
- Returns are rounded to 8 decimal places (the stored precision) before winners are picked, so finalize and a later recompute always agree.
- If two picks tie for the worst return, a missing player's picks-value $1 is credited in the pick of the lower participant id (both picks have the same return that week; they can differ later).
- A missed pick's credited $1 counts in "dollars put in" for the picks-value metric.
- Picks value ranks by value; every player has the same dollars in, so it's the same as ranking by gain.

**Parts touched:** backend/app/domain/ (scoring, tie_rule, missed_pick_rule, portfolio, standings — new, core), backend/tests/unit/domain/, context/ARCHITECTURE.md, context/PLAN.md.

## 2026-12-03 — Phase 5: pick submission (branch phase-5-picks)

**What:** Submit and change picks through the API, with the player taken from the Access email.

- Endpoints under `/api/v1`: `GET /participants`, `GET /weeks/current`, `GET /weeks`, `GET /weeks/{id}`, `PUT /weeks/{id}/picks/{participant_id}` (body `{"ticker": "..."}`), `GET /tickers/{symbol}` (BRK.B, BRK/B and BRK-B all work).
- `api/deps.py`: `current_player` (Access header; `DEV_USER_EMAIL` fallback in dev only; 401 `not_signed_in`, 403 `unknown_player`), `get_now` clock dependency. Every feature route requires a known player; `/health` doesn't.
- `api/errors.py` + `services/errors.py`: every error is `{"code", "message"}`, including validation errors (`invalid_request`) and unknown routes (`not_found`).
- `services/weeks.py`: pick window (open from the previous week's lock, locked at `lock_at` or once status isn't `open`), current week, week view with picks and the missing list.
- `services/picks.py`: `submit_pick` — own pick only, allowed ticker, no duplicate stock in a week (savepoint catches a simultaneous insert), every change logged in pick_history.
- `db/repositories.py`: `get_pick_for_security`.
- `scripts/dev_seed.py`: dev-only — loads tickers from the configured provider and opens the week taking picks, for manual testing until phase 7's CLI.
- Tests: 59 new (203 total). `tests/integration/test_picks_api.py` covers edit before the lock, refused at/after the lock, unknown email refused, the missing list, plus taken stock, race, someone else's pick, next week not open yet, dev/prod identity, ticker check. `tests/unit/services/test_pick_window.py` covers the window incl. an MLK-Day Friday lock. `tests/unit/test_api_identity_and_errors.py` covers refusals before any DB lookup and the error format.

**Interpretations (no game rule changed; flag if you disagree):**
- Players may only submit their own pick (follows the phase 3 decision "players submit their own picks").
- `GET /weeks/current` = the week taking picks now (not the running week).
- New error codes beyond the plan's examples: `not_signed_in`, `not_your_pick`, `week_not_open`, `week_not_found`, `unknown_participant`, `no_current_week`, `invalid_ticker`, `invalid_request`, `pick_conflict`.
- Participant emails are not returned by the API.

**Parts touched:** backend/app/main.py, backend/app/api/ (deps, errors, schemas, participants, weeks, picks, tickers), backend/app/services/ (errors, weeks, picks), backend/app/db/repositories.py, backend/scripts/dev_seed.py, backend/tests/ (integration/test_picks_api.py, unit/services/, unit/test_api_identity_and_errors.py), context/ARCHITECTURE.md, context/README.md, context/PLAN.md.

## 2026-12-03 — Phase 4 decisions applied (branch phase-4-prices)

- Cole chose all three recommendations: AMEX = NYSE MKT; reject non-common stock by symbol pattern (`domain/tickers.py: is_common_stock_symbol`, new reason `not_common_stock`); keep Tiingo's stale post-delisting bar and handle it in phase 7 reconcile.
- Effect on the real list (2026-12-03): 6,262 allowed tickers (was 7,345 under the original rule).
- Added a handoff section to context/PLAN.md for starting a new chat.

**Parts touched:** backend/app/domain/tickers.py (core), backend/app/services/tickers.py, backend/tests/unit/domain/test_tickers.py, context/PLAN.md, context/CHANGELOG.md.

## 2026-12-03 — Phase 4: price provider (branch phase-4-prices)

**What:** Price-source interface, Tiingo client, fake provider, ticker rules, price caching, rate limiter.

- `backend/app/providers/`: `PriceProvider` interface + errors; `TiingoProvider` (daily prices, ticker meta, supported-tickers zip, IEX live quotes; JSON → Decimal, never float); `FakeProvider` (exact bars for tests, deterministic synthetic prices for dev); `RateLimiter` (rolling 40/hour, 900/day; refuses before sending); `get_provider()` from `PRICE_PROVIDER`.
- `backend/app/domain/tickers.py` (core): `normalize_ticker` (BRK.B, BRK/B → BRK-B) and `rejection_reason` exactly as the plan states (Stock, USD, NYSE/NASDAQ/NYSE MKT, price data no older than 7 days).
- `backend/app/services/tickers.py`: `sync_supported_tickers` (bulk upsert of allowed listings; one row per ticker; never deactivates) and `check_ticker`.
- `backend/app/services/prices.py`: `ensure_daily_prices` fetches only missing trading days (daily_prices is the cache), never past a security's last_trade_date.
- `backend/app/domain/calendar.py` (core): `trading_days` no longer errors when asked to start before the calendar's first session (2020-01-01 was a holiday).
- Tests: recorded real Tiingo responses (NVDA 10:1 split week, TWTR's last days, unknown ticker, BRK-B meta, IEX quotes, a 13-row sample of the supported-tickers list) served with respx; rate limiter with a fake clock; ticker rules; fake provider; ticker sync rejects ETF/mutual fund/OTC/stale listings; price caching. `tests/conftest.py` now blocks any non-loopback network connection and strips app settings from the environment so a developer's .env can't change results. 123 tests.
- Dependencies: httpx (main); respx, time-machine (dev). `scripts/record_tiingo_fixtures.py` to re-record.

**Checked live with Cole's key (2026-12-03):**
- Free plan includes IEX intraday quotes (`/iex/`), so the 15-minute `snapshot_live` job is possible. After hours `last` is empty; the client falls back to `tngoLast`.
- Official free limits: 50 requests/hour, 1,000/day, 1 GB/month bandwidth ([Tiingo docs](https://api.tiingo.com/documentation)). No official monthly unique-ticker cap found; the 500/month figure only appears in older third-party posts.
- Supported-tickers list: 109,483 rows. See the open questions below.

**Questions found in the real data (decided by Cole, see the entry above):**
1. Tiingo labels preferred shares, warrants, units, rights and exchange test tickers as assetType "Stock". Under the plan's rule, 7,345 listings are allowed, of which about 1,260 are not common stock.
2. Tiingo mostly calls NYSE MKT "AMEX" (242 current stocks, vs 50 labelled "NYSE MKT"). Same exchange (NYSE American).
3. Tiingo adds one stale bar after a stock stops trading (TWTR: 2022-10-28, volume 0, open = close = last close). Prices are stored as returned for now; `DailyBar.volume` exposes it.

**Parts touched:** backend/app/providers/ (new), backend/app/services/ (new), backend/app/domain/tickers.py (new, core), backend/app/domain/calendar.py (core), backend/scripts/, backend/tests/ (conftest, unit/providers, unit/domain/test_tickers.py, integration/test_ticker_and_price_services.py, fixtures/tiingo), backend/pyproject.toml, backend/uv.lock, context/ARCHITECTURE.md, context/README.md, context/PLAN.md.

## 2026-12-03 — Phase 3 decisions (branch phase-3-database)

- Cole approved seeding player emails from `.env`.
- Cole decided not to track who submitted a pick (no `submitted_by` column).

**Parts touched:** context/PLAN.md (decisions table), context/CHANGELOG.md.

## 2026-12-03 — Phase 3: database (branch phase-3-database)

**What:** All eight fact tables, their migration, repositories, and player seeding.

- `backend/app/db/models.py`: participants, weeks, securities, picks, pick_history, daily_prices, rollovers, week_results, with the plan's types (NUMERIC(14,4) prices, NUMERIC(12,8) returns, timestamptz) and database checks (lower-case emails, upper-case tickers, week status values, month_key matches end_date, positive prices/splits, renamed needs successor, picked results need prices). Unique (week, participant) and (week, security) on picks; one active row per ticker.
- Migration `0002_eight_fact_tables` (autogenerated from the models, reviewed).
- `backend/app/db/repositories.py`: thin data access for every table (flush, never commit). `save_pick` logs every change in pick_history; price upsert and `replace_week_results` are idempotent.
- `backend/app/db/seed.py`: upserts Cole, Jon and Aditya with emails from `PLAYER_EMAIL_COLE/_JON/_ADITYA`; runs on api start after migrations.
- Tests: migrate base→head→0001→head, models match migrations (no forgotten migration), 21 repository tests on the test database (each test rolls back).
- `.env.example`: `PLAYER_EMAIL_*`; `DEV_USER_EMAIL` now defaults to a seeded player.

**Parts touched:** backend/app/db/ (models, repositories, seed; core), backend/app/config.py (core), backend/migrations/ (env.py, versions/0002; core), backend/Dockerfile, backend/tests/integration/, .env.example, context/ARCHITECTURE.md, context/PLAN.md.

**Notes:**
- Seeding reads emails from `.env` instead of hard-coding them in a migration, so real addresses stay out of Git and can change with a restart. Approved by Cole.
- `pick_history.old_security_id` is NULL for a first submission so the audit log shows every submission, not only changes.

## 2026-12-03 — Phase 2: trading calendar + weeks (branch phase-2-calendar)

**What:** Pure week logic on the NYSE calendar.

- `backend/app/domain/calendar.py`: `WeekSpan` (anchor, start_date, end_date, lock_at in UTC, month_key, trading_days, start_at, end_at); `week_for_anchor`, `week_containing`, `next_week`, `previous_week`, `week_open_for_picks(at)`, `running_week(at)`; helpers `is_trading_day`, `trading_days`, `session_open`, `session_close`, `previous_trading_day`, `anchor_for`, `to_eastern`.
- Week rule as implemented: a week is the NYSE sessions from a Tuesday up to the next Tuesday; lock = close of the session before the first one. This gives exactly the plan's lock and holiday rules (see context/ARCHITECTURE.md, "Weeks").
- Tests (`tests/unit/domain/test_calendar.py`): normal week, MLK Day (both sides), Thanksgiving week (Thursday closed, Friday 1 PM close), week crossing months, Labor Day pulling the month key back, Tuesday holiday with a 1 PM early-close lock (July 4 2028, Christmas 2029), Good Friday, daylight saving, every week 2026–2030 chaining with no gaps or overlaps, which week is open/running around each lock.
- `tests/unit/domain/test_domain_is_pure.py`: fails if anything in `domain/` imports db/network/env modules or calls `.now()`/`.today()`.
- Dependency: exchange_calendars (brings pandas).

**Parts touched:** backend/app/domain/ (new; core), backend/tests/unit/domain/, backend/pyproject.toml, backend/uv.lock, context/ARCHITECTURE.md, context/PLAN.md.

**Notes:** A Tue..Mon span with no trading days at all raises an error; the plan has no rule for a full-week market closure.

## 2026-12-03 — Phase 1: skeleton (branch phase-1-skeleton)

**What:** FastAPI app, settings, health check, Docker Compose with Postgres, Alembic baseline.

- `backend/app/config.py`: pydantic-settings `Settings` for every variable in the plan, read from the environment and the repo-root `.env`; `get_settings()` cached.
- `backend/app/db/`: declarative `Base` with a constraint naming convention (stable migration names); engine + per-request session; `database_is_up()`.
- `GET /health` (and `/api/v1/health`): `{"status":"ok","database":"ok"}`, or 503 with `database: "unavailable"`.
- Alembic: `alembic.ini`, `migrations/env.py` (URL from settings), empty baseline revision `0001`.
- `backend/Dockerfile` (python:3.12-slim + uv, non-root); runs `alembic upgrade head` then uvicorn.
- `docker-compose.yml`: `db` (postgres:16, healthcheck, `pgdata` volume) and `api` (waits for healthy db, own healthcheck). Ports bound to 127.0.0.1 only.
- `.env.example`: added `POSTGRES_USER/PASSWORD/DB`, `DB_PORT`, `API_PORT`.
- Tests: unit health tests (db up, db down, both paths, /docs); integration tests (health against real Postgres, migrate up/down) that need `TEST_DATABASE_URL` and refuse any database not ending in `_test`. CI now runs a Postgres service so integration tests run on every push.
- Dependencies: fastapi, uvicorn[standard], pydantic-settings, sqlalchemy (2.x), psycopg[binary], alembic; dev: httpx.

**Parts touched:** backend/app/ (main.py, config.py, api/health.py, db/), backend/migrations/, backend/alembic.ini, backend/Dockerfile, backend/.dockerignore, backend/pyproject.toml, backend/uv.lock, backend/tests/, docker-compose.yml, .env.example, .github/workflows/ci.yml, context/README.md, context/PLAN.md.

**Notes:**
- The plan lists `/health` in the API table (under /api/v1) but the phase 1 test and deployment use bare `/health`; both paths are served.
- The `worker` container is left out until phase 7, when it has jobs to run.
- Starlette now warns that `httpx` in its TestClient is deprecated in favor of `httpx2`. Harmless today; revisit in phase 4, since respx (the planned HTTP mock) targets httpx.

## 2026-12-03 — Phase 0: repo + workflow

**What:** Project scaffolding and shared AI context.

- Shared context folder: README (start here), RULES, ARCHITECTURE, DOS_AND_DONTS, PLAN (build plan v1 + phase status + build-decisions table), this CHANGELOG.
- CLAUDE.md and AGENTS.md point every AI tool to context/README.md.
- Python 3.12 project in backend/ managed by uv (pyproject.toml + uv.lock); ruff for lint/format, pytest for tests.
- One smoke test (backend/tests/unit/test_smoke.py).
- GitHub Actions CI: ruff check, ruff format --check, pytest on every push and PR.
- .env.example with fake values for every setting in the plan; .gitignore keeps .env out of Git.

**Parts touched:** context/, CLAUDE.md, AGENTS.md, backend/pyproject.toml, backend/uv.lock, backend/.python-version, backend/app/, backend/tests/, .github/workflows/ci.yml, .env.example, .gitignore.

**Result:** private repo ColeDiGregorio/jongstocken created; first CI run green.

**Notes:** DATABASE_URL in .env.example uses the `postgresql+psycopg://` scheme (psycopg 3, SQLAlchemy 2.0's default modern driver). The driver itself is added in phase 1.
