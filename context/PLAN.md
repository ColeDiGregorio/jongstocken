# jongstocken — Build Plan v1

Dec 3, 2026 · @Cole

## Phase status

Updated at the end of every phase. A phase is **done** only after its "Done when" test passes, CHANGELOG.md has an entry, manual test steps were given, and Cole confirmed.

| # | Phase | Status |
| --- | --- | --- |
| 0 | Repo + workflow | Done (confirmed by Cole 2026-12-03) |
| 1 | Skeleton | Done (merged in PR #1, confirmed by Cole 2026-12-03) |
| 2 | Trading calendar + weeks | Done (confirmed by Cole 2026-12-03; PR #2) |
| 3 | Database | Done (confirmed by Cole 2026-12-03; on main via PR #6). Aditya's email still a placeholder |
| 4 | Price provider | Done (confirmed by Cole 2026-12-03; on main via PR #6) |
| 5 | Pick submission | Done (confirmed by Cole 2026-12-03; on main via PR #6) |
| 6 | Scoring | Done (confirmed by Cole 2026-12-03; PR #7) |
| 7 | Jobs | Done (confirmed by Cole 2026-12-03; PR #8) |
| 8 | Standings + portfolios endpoints | Done (confirmed by Cole 2026-12-03; PR #9) |
| 9 | Deploy | Done (confirmed by Cole 2026-12-03; PRs #10, #11): live at https://jongstocken.com behind Access; Cole signed in from his phone and /api/v1/participants returned 200; strangers redirected to the Access login. Aditya's email still to add |

## Handoff (where the build stands)

Updated 2026-12-04. Phases 0–9, the frontend and the Research section (R1–R7, context/RESEARCH_PLAN.md) are done, on main and live. The Wheel (W1–W4, context/WHEEL_PLAN.md) is done and on main (PRs #26–#29). The Wildcard (context/WILDCARD_PLAN.md) was approved 2026-12-18 (PR #32); WC1–WC3 are done, merged (PRs #33–#35) and deployed 2026-12-18. No development in progress. One phase branch off main, one PR into main.

- Workflow with Cole: one branch per phase; commit locally; push and open the PR only when Cole says "push"; Cole merges; start the next phase only after he confirms.
- Now: everything on main is deployed (last: PR #35, 2026-12-18, through `deploy/release.sh` after a backup; server checkout at #35 (`1eecb48`), migration 0008 ran, /health ok; the worker drew the first Wildcard, "Tickers starting with S", for week 3). Docs-only PRs (e.g. #30) need no deploy. Live at https://jongstocken.com via the `homelab` tunnel; code in `~/docker/jongstocken` on `ssh homelab` (read-only deploy key "homelab"); server `.env` written (prod, Tiingo, Access). Backups: `deploy/backup.sh` nightly at 08:00 UTC via `jongstocken-backup.timer`, copied to Google Drive (`gdrive:jongstocken-backups`, rclone scope drive.file).
- Cloudflare (account of coledigregorio@gmail.com): Zero Trust team `jongstocken` (`jongstocken.cloudflareaccess.com`); Access app `jongstocken` (Public DNS destination jongstocken.com, 1-month session (730h, raised from 1 week at Cole's request), One-time PIN login only); reusable policy `jongstocken players` (Cole, Jon). DNS: proxied CNAME jongstocken.com → the homelab tunnel. The `Allow emails` policy belongs to the Warp Login App; leave it.
- Game: week 1 opened 2026-12-03 (`open-first-week 2026-12-08`): held Tue Dec 8 – Mon Dec 14, picks lock Mon Dec 7, 4:00 PM ET; 6,262 allowed tickers loaded. Participant ids: 1 Cole, 2 Jon, 3 Aditya. Picks are made on the site (This week).
- Aditya (2026-12-04): his email is set in the server `.env` (`PLAYER_EMAIL_ADITYA`; participant 3 updated, the placeholder warning is gone) and he's invited to the repo with write access (GitHub `adityakalkar`). Jon (`jfakto14`) has write access. Still to do: add Aditya's email to the Access policy `jongstocken players` (Zero Trust → Access → Policies), or Access won't let him in.
- Server facts (checked 2026-12-03): Ubuntu, Docker Compose, UTC clock; cloudflared is a systemd service reading `/etc/cloudflared/config.yml` (serves coledigregorio.com → :8080); another Postgres holds 127.0.0.1:5432, so jongstocken's db publishes no port in prod; rclone and a read-only deploy key added during phase 9.
- Local dev: Docker via OrbStack (db, api, worker); `.env` exists (random DB password, Cole's Tiingo key, Cole's and Jon's emails; Aditya's email still a placeholder). Integration tests use the `jongstocken_test` database (README).

## Decisions made during the build

Decisions Cole made on problems the plan didn't foresee. Newest first; each also has a CHANGELOG.md entry.

| Date | Phase | Decision |
| --- | --- | --- |
| 2026-12-23 | kalshi | The Kalshi section (context/KALSHI_PLAN.md, KX-D1–KX-D16): an **add-on** showing Jon's paper bets on NBA games, uploaded by his trader through an upload-only Cloudflare service token, results from Kalshi's public data, never part of Standings. Tipoff is checked against the game's start on Kalshi and late bets don't count; the api refuses impossible prices and costs. Two tables (migration 0009), two settings, job `settle_kalshi`. Added 2026-12-28: Jon's earlier bets are imported once and summed on their own line, not in the main record (KX-D14); a market must be an NBA market for its game (KX-D15); a partway settlement counts in profit and loss but in neither won nor lost (KX-D16). |
| 2026-12-18 | wildcard | Sector groups stay as built in WC1 (`SECTOR_GROUPS`, WILDCARD_PLAN.md): Media is in Consumer, Telecommunication in Technology, Chemicals and Metals & Mining in Industrials, and Real Estate fits no group. |
| 2026-12-18 | wildcard | The Wildcard (context/WILDCARD_PLAN.md, WC-D1–WC-D21): an **add-on**, not a change to the game. Each week a random restriction (ticker letters/length, sector, market cap); each player with a regular pick may pick one stock that fits it and wager 0–5 points (1st +wager, last −wager). Its own page `/wildcard` with its season table and a separate Regular points read-out (+5/+3/+1), never added together. Standings, finalize, `week_results`, portfolios and the Wheel are unchanged; finalize never waits for it (own `draw_wildcard` and `score_wildcard` jobs). Finnhub checks sector and market-cap picks only; without a key the Wildcard draws ticker rules only and the site still starts. Tables `wildcard_rules`, `wildcard_picks`, `wildcard_pick_history` (migration 0008). |
| 2026-12-04 | wheel | The Wheel (context/WHEEL_PLAN.md, W-D1–W-D8): a weekly random stock as a **benchmark**: it never wins a week or ranks, but each player's beat/lost/tied vs it is tracked. Spins right after the lock from any allowed stock not picked that week; missed-pick penalty and void weeks unchanged; a stopped stock stays cash; no spin = it sits the week out; starts with week 1. Stored in its own table `wheel_picks` (migration 0007), not as a participant; it has its own $1-per-spin portfolio, never in Shared; named "The Wheel" (display name changeable in the frontend). W1–W3 merged (PRs #26–#28). W4 (Cole, 2026-12-04): its own page `/wheel` with a slot machine that replays the week's spin and pulls random stocks just for fun (never stored, never counts); its portfolio moves there. |
| 2026-12-04 | deploy | Jon and Aditya have write access and GitHub's free plan can't protect `main`, so every deploy goes through `deploy/release.sh`: it deploys only commits that are PRs merged by Cole and refuses anything else (Cole chose this over GitHub Pro). |
| 2026-12-04 | research | R7 (RESEARCH_PLAN.md): annual financials and insider sentiment on the stock page, live prices over Finnhub's websocket (D11: that socket takes the key in its URL, never logged), links from Portfolios and Standings. Merged and deployed by Cole (PR #21). |
| 2026-12-04 | research | Watchlist per player (RESEARCH_PLAN.md R5): table `watchlist_items` (migration 0006), each player's own list, at most 25; display only, the game never reads it. Links from the game into Research and an earnings badge on picks (R4). No price chart. |
| 2026-12-04 | research | `securities.name` is empty (Tiingo's ticker list has no names), so Research search can't match names. Option A: when the local search has fewer than 5 hits, Finnhub's symbol search adds name matches, allowed stocks only; nothing written to securities. |
| 2026-12-04 | research | A Research section apart from the game (context/RESEARCH_PLAN.md): Finnhub's free API, for Research only (Tiingo stays the game's only price source). Answers cached in memory, never stored; one display table `research_views` (shared recently viewed, migration 0005); earnings calendar shows allowed stocks only. New setting FINNHUB_API_KEY (optional). |
| 2026-12-03 | frontend | Cole asked for a quick v1 frontend in one go from context/DESIGN.md, with liberties. Built: React + Vite + TS served by the api container; backend additions `GET /me`, `GET /weeks/running`, static serving. Deviations from the spec are listed in DESIGN.md ("Quick v1 build"). |
| 2026-12-03 | 9 | Access login is One-time PIN only: the account's only login method was Cloudflare dashboard SSO, which admits only Cloudflare account members, so Jon and Aditya couldn't have signed in. The players' allow policy is a new reusable policy, separate from the Warp Login App's. |
| 2026-12-03 | 9 | The api verifies Cloudflare Access's signed JWT (`Cf-Access-Jwt-Assertion`, settings `CF_ACCESS_TEAM_DOMAIN` + `CF_ACCESS_AUD`) and takes the player's email from it; the plain email header is ignored once configured. Prod refuses to start without it. New dependency: PyJWT[crypto]. |
| 2026-12-03 | 9 | Hosting: the L480's existing cloudflared service (one more ingress rule), code in `~/docker/jongstocken`; domain jongstocken.com bought on Cloudflare Registrar. Backups: nightly `deploy/backup.sh` (systemd timer) to `~/jongstocken-backups`, copied off the machine with rclone. |
| 2026-12-03 | 8 | A rollover is saved when asked for, bought at the next market open, with `rollovers.start_price` NULL until that open is stored; fetch_prices fills it in. Until then the position stays cash (migration 0004, core). |
| 2026-12-03 | 7 | Live prices from snapshot_live go in a ninth table, `live_quotes` (one row per stock, overwritten every 15 minutes): a display cache, not a fact; scoring never reads it. |
| 2026-12-03 | 7 | A pick whose stock stopped trading before the week started, and wasn't changed before the lock, counts as a missed pick (worst return, can't win, $1 credited in the worst pick). |
| 2026-12-03 | 3 | Players' Access emails live in `.env` (`PLAYER_EMAIL_COLE/_JON/_ADITYA`) and are synced into participants on api start; no real emails in Git. |
| 2026-12-03 | 4 | Tiingo's "AMEX" counts as NYSE MKT (same exchange, NYSE American). BATS and NYSE ARCA stay excluded (their "stocks" are mostly mislabeled leveraged funds). |
| 2026-12-03 | 4 | Only common stock: preferreds (-P), warrants (-WS, -W, NASDAQ 5th letter W), units (-U, -UN, NASDAQ U), rights (-R, -RT, NASDAQ R) and exchange test tickers are rejected by symbol pattern, even though Tiingo labels them "Stock". Class shares (BRK-B) are allowed. |
| 2026-12-03 | 4 | Tiingo's stale bar after a stock stops trading (volume 0, repeats last close) is stored as returned. Phase 7 reconcile treats a volume-0 bar repeating the previous close as "did not trade" when flagging tickers to mark delisted. |
| 2026-12-03 | 3 | No `submitted_by` tracking: players submit their own picks, so "records who submitted it" in the API table needs no extra column. |

## How Claude Code uses this plan

This plan is the build spec: build it phase by phase, in order, and treat every decision here as settled.

1. In phase 0, copy this plan into context/PLAN.md and put the rules below into context/RULES.md, so every session and every contributor's AI starts from them.
2. Work one phase at a time. A phase is done only when its "Done when" test passes, CHANGELOG.md has an entry, and you have given step-by-step manual test instructions. Then stop and wait for Cole to confirm before starting the next phase.
3. Update the phase status in context/PLAN.md at the end of each phase.
4. Don't change a decided rule, the data model or the tech stack on your own. If the spec is ambiguous, ask instead of guessing.
5. Never call the live Tiingo API from tests; use the fake provider and recorded responses.
6. Never commit secrets; real values live only in .env.

**When something unexpected comes up.** If you hit a problem this plan didn't foresee (a data quirk, a library limit, a rule that doesn't cover a case, a design that won't hold), stop before working around it. Scan the whole project: this plan, context/, the code and the tests. Weigh the options against the full scope (the game rules, scoring, data model, later phases and the planned frontend), not just the file in front of you. Then present the best solution to Cole, with the other options and their trade-offs, and wait for his go-ahead before building it. Once he decides, record the decision in context/PLAN.md and CHANGELOG.md.

## Game rules (decided)

jongstocken is a Python backend that tracks one weekly stock pick each from Cole, Jon and Aditya, scores the week, and keeps weekly, monthly and all-time standings. This version is backend only; the frontend gets its own plan once the design plan is ready.

| Rule | Decision |
| --- | --- |
| Picks per week | Exactly one per person |
| Allowed picks | US-listed common stocks only (no ETFs, crypto, OTC) |
| Duplicate picks | Not allowed; whoever submits a taken stock second must pick again |
| Pick visibility | Everyone's pick shows as soon as it is submitted |
| Submission | Opens at the previous week's lock; editable until this week's lock |
| Lock | Market close on the last trading day before the week starts, from the NYSE calendar (normally Monday 4:00 PM ET; 1:00 PM on early-close days) |
| Week result | Split-adjusted % change from the week's first open to its last close (normally Tuesday open to Monday close) |
| Holidays | Start at the first trading day's open, end at the last trading day's close before the next start |
| Missed pick | Logged and shown as missing; counts as a loss in standings |
| Ties | Shared win, built so the rule can be swapped later |
| Dividends | Ignored: price change only, adjusted for splits |
| Ticker changes | The position follows the stock to its new ticker |
| Stock stops trading | Frozen as cash at its last close. Before the lock: pick again. During a running week: that last close ends the week. Held position: the picker may roll the cash into a new stock |
| Month of a week | The month the week ends in |
| History | Starts fresh with the first week on the site |
| Identity | Your Cloudflare Access login (email) tells the site who you are; no PINs, no accounts |
| Time zone | Everything in America/New\_York |

**The money.** Outside the app, each of you puts $1 into every pick each week, and every position is held. The site models two views of that money:

- **Personal portfolio:** $1 in each stock *you* picked, held forever — your score as a stock picker.
- **Shared portfolio:** the real holdings — $1 × 3 people in every pick, held forever. All three of you own the same thing, so there is one shared view.

**Stocks that stop trading.** An acquired or delisted stock is frozen as cash at its last close in both portfolios. Its picker may roll that cash into a new allowed stock, bought at the next trading day's open; the rollover is logged.

## Scoring

Every standing is computed from the same stored weekly results, so the official monthly rule can be chosen later without changing data.

**Weekly.** Each pick's return:

```latex
r = \frac{C_{\text{end}} \times \prod_{d=\text{start}+1}^{\text{end}} s_d}{O_{\text{start}}} - 1
```

O is the first day's raw open, C the last day's raw close, and s\_d Tiingo's split ratio for each trading day after the start (1 on most days). Tiingo's adjusted prices are not used, because they also fold in dividends.

The highest r wins the week. Ties share the win.

**Monthly and overall.** All three metrics are tracked side by side; none is "official" yet.

| Metric | Monthly (weeks ending that month) | Overall (all weeks) |
| --- | --- | --- |
| Sum of weekly % | Add each week's r | Add every week's r |
| Weekly wins | Count of wins; tiebreak by sum of % | Same, all time |
| Picks value | Value at month end of $1 in each pick made that month | Current value of $1 in every pick ever made, vs. dollars put in |

**Missed pick = a loss.** The missing person gets that week's *worst* submitted return and can't win the week. In the picks-value metric they are credited with $1 in that worst pick. If all three miss, the week is void. This credit is for scoring only: the shared portfolio holds only stocks someone actually picked.

**Swappable rules.** Tie handling and the missed-pick penalty each live in one small function with its own tests, so changing either is a one-file change.

## Tech stack

Python throughout, since all three of you like it, with boring, well-documented pieces that AI tools know well.

| Layer | Choice | Why |
| --- | --- | --- |
| Language | Python 3.12 | Everyone knows it |
| Web API | FastAPI | Typed, auto-generated docs at /docs, easy for friends to add routes |
| Validation | Pydantic v2 | Request/response models double as documentation |
| Database | PostgreSQL 16 (Docker) | Already planned for the home lab; solid for money math and history |
| ORM + migrations | SQLAlchemy 2.0 + Alembic | Schema changes are versioned files, reviewable in PRs |
| Background jobs | APScheduler in a separate worker container | Price fetches and week finalization run apart from the API |
| Market calendar | exchange\_calendars (NYSE) | Knows holidays and half days, so week edges are right |
| Price data | Tiingo end-of-day API, free tier | Free account, clean daily open/close with split data; behind an interface so it can be swapped |
| Money math | Python Decimal, NUMERIC columns | No float rounding errors |
| Identity | Cloudflare Access email header | Access already knows who signed in, so the app stores no passwords; locally, a dev setting picks the player |
| Packaging | uv + pyproject.toml | One command to install and run |
| Quality | ruff (lint + format), pytest, time-machine, respx | Tests can freeze time and fake the price API |
| Runtime | Docker Compose: db, api, worker | Same setup on laptops and the L480 |

Tiingo's free Starter tier allows 50 requests an hour and 1,000 a day ([pricing notes](https://www.github.com/smartcontractkit/external-adapters-js/blob/main/packages/sources/tiingo/README.md)), far more than 3 picks a week needs. Mid-week numbers refresh every 15 minutes in market hours if Tiingo's free intraday feed allows it (checked in phase 4); otherwise once a day after the close. A built-in rate limiter caps use at 40 requests an hour and 900 a day. Held positions grow by about 3 tickers a week, so their daily refresh is spread across the evening to stay under the hourly cap. If the free plan also caps unique tickers per month (one user report says 500), held positions switch to a weekly refresh. The free plan is licensed for internal use only, so the site stays behind Cloudflare Access.

## Data model

Eight tables store facts; portfolios and standings are computed from them, never stored by hand.

| Table | Key columns | Notes |
| --- | --- | --- |
| participants | id, name, display\_name, email, active | Seeded with Cole, Jon, Aditya |
| weeks | id, start\_date (first trading day), end\_date (last trading day), lock\_at, month\_key (YYYY-MM of end), status | status: open (taking picks while the previous week runs) → locked (running) → final (or void); stays locked until every price it needs is stored |
| securities | id, ticker, name, exchange, asset\_type, status, successor\_id, last\_trade\_date, final\_price | Valid tickers, used to reject ETFs/OTC; status = active, renamed or delisted; a renamed row points to its successor |
| picks | id, week\_id, participant\_id, security\_id, submitted\_at, updated\_at | Unique (week, participant) and (week, security) |
| pick\_history | id, pick\_id, old\_security\_id, new\_security\_id, changed\_at | One row per change made before the lock |
| daily\_prices | security\_id, trade\_date, open, close, split\_factor, source, fetched\_at | Unique (security, date); raw prices, splits applied in code |
| rollovers | id, from\_pick\_id, to\_security\_id, rolled\_on, start\_price | Cash from a stock that stopped trading, moved into a new stock by its picker; start\_price is NULL until the buy-day open is stored (phase 8 decision) |
| week\_results | week\_id, participant\_id, start\_price, end\_price, return\_pct, missed, effective\_return\_pct, is\_winner | Written when a week finalizes; recomputable any time |

- **Portfolios** come from picks + daily\_prices: each pick is a $1 position from its week's start price; a stock that stopped trading holds its last close as cash until rolled over.
- **Missing picks** are a pick row that doesn't exist; the week view lists who is missing.
- **Auditing:** pick\_history records every change made before the lock.

## Repo layout

The game logic sits in one pure layer with no database or network, so it is easy to test and hard for a feature branch to break.

```
jongstocken/
├── CLAUDE.md            # points every AI to context/README.md
├── AGENTS.md            # same pointer for non-Claude tools
├── context/             # shared AI context folder
│   ├── README.md        # start here → read RULES.md
│   ├── RULES.md         # owned by Cole + Claude
│   ├── ARCHITECTURE.md  # layers, data model, extension points
│   ├── DOS_AND_DONTS.md
│   ├── PLAN.md          # this plan, phase status
│   └── CHANGELOG.md     # every change + parts it touched
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI app
│   │   ├── config.py        # settings from .env
│   │   ├── domain/          # PURE: calendar, scoring, standings
│   │   ├── services/        # use cases: picks, prices, results
│   │   ├── providers/       # price source interface, tiingo, fake
│   │   ├── db/              # models, session, repositories
│   │   ├── api/             # one router file per feature
│   │   ├── jobs/            # scheduled tasks
│   │   └── cli.py           # admin: open first week, recompute, refetch, rename/delist ticker
│   ├── migrations/          # Alembic
│   ├── tests/unit/ tests/integration/
│   └── pyproject.toml
├── docker-compose.yml       # db, api, worker
├── .env.example             # no real secrets committed
└── .github/workflows/ci.yml # ruff + pytest on every push
```

**Rules of the road for contributors**

- Core (domain/, db/models, migrations, config) is Cole's; changes there need his review.
- A new feature = its own branch, its own router in api/, its own service, its own tests.
- Every change adds a CHANGELOG.md entry naming the parts it touched.
- Each step ends with the AI's step-by-step test instructions; the branch owner runs them before pushing.
- Cole merges into main once tests pass; no formal approval gate beyond that.

## API v1 and jobs

The API is JSON only and versioned under /api/v1, so a frontend can be added later without changes.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /health | API + database up |
| GET | /participants | The three players |
| GET | /weeks/current | Current week: dates, lock time, picks, who's missing |
| GET | /weeks, /weeks/{id} | Week history and detail |
| PUT | /weeks/{id}/picks/{participant\_id} | Submit or change a pick (ticker); refused after lock; records who submitted it |
| GET | /tickers/{symbol} | Check a ticker is an allowed US stock |
| GET | /standings/weekly/{week\_id} | Returns, winner(s), misses |
| GET | /standings/monthly/{yyyy-mm} | All three monthly metrics |
| GET | /standings/overall | All three all-time metrics |
| GET | /portfolios/{participant\_id} | Personal $1-per-pick portfolio, frozen positions shown as cash |
| POST | /portfolios/{participant\_id}/rollovers | Roll a frozen position into a new stock (ticker) |
| GET | /portfolios/shared | The real shared holdings |

**Jobs (worker container, ET, trading days only)**

| When | Job | Effect |
| --- | --- | --- |
| Every 15 min, market hours | snapshot\_live | Latest price for the running picks; display only, never used for results (if free intraday works) |
| Each week's lock\_at (market close from the NYSE calendar) | lock\_week | Next week's picks frozen and misses recorded; the week after opens for picks |
| Daily, 6:00 PM | fetch\_prices | Day's open/close for running picks; held positions refreshed in batches within the rate cap |
| Daily, 6:30 PM | reconcile | Fills missed fetches; flags any ticker that fails two trading days in a row for Cole to mark renamed or delisted |
| Last trading day of a week, 7:00 PM, retried hourly until it succeeds | finalize\_week | Runs only once every needed price is stored; writes week\_results; week → final |

All jobs are idempotent, and `cli.py recompute` rebuilds every result from stored prices.

## Build details

These settle the details a builder would otherwise have to guess.

**Settings (.env, listed in .env.example with fake values)**

| Variable | Used for |
| --- | --- |
| DATABASE\_URL | Postgres connection |
| TIINGO\_API\_KEY | Price data (production: Cole's key) |
| PRICE\_PROVIDER | tiingo or fake; fake by default in tests and local dev |
| DEV\_USER\_EMAIL | Local dev only: which player you are when there is no Access login |
| ENV | dev or prod; in prod, a request without a valid Access token is refused, and the api won't start without the CF\_ACCESS settings |
| CF\_ACCESS\_TEAM\_DOMAIN, CF\_ACCESS\_AUD | Cloudflare Access team domain and application AUD tag; the api verifies Access's JWT with them (required in prod) |
| TIINGO\_HOURLY\_CAP, TIINGO\_DAILY\_CAP | Rate limiter (defaults 40 and 900) |

**Identity.** In prod the player comes from the email in Cloudflare Access's signed JWT (Cf-Access-Jwt-Assertion, verified against the team's keys and the app's AUD tag), matched to participants.email (case-insensitive). Without Access settings (local dev) it comes from the Cf-Access-Authenticated-User-Email header. Never expose the api port beyond 127.0.0.1 regardless.

**Allowed tickers.** Load Tiingo's supported-tickers list into securities. Accept rows with assetType Stock, priceCurrency USD, a recent endDate, and exchange NYSE, NASDAQ or NYSE MKT; reject ETFs, funds and OTC. Normalize input to upper case and accept BRK.B or BRK/B for Tiingo's BRK-B. US-listed ADRs count as stocks unless Cole says otherwise.

**Numbers and time.** Prices are stored as NUMERIC(14,4), returns as NUMERIC(12,8), converted from the API through strings into Decimal, never through float. Split factor defaults to 1. Timestamps are stored as timestamptz in UTC and shown in America/New\_York; trading days come only from exchange\_calendars (XNYS).

**Errors.** API errors return JSON with a short code and message (for example pick\_locked, ticker\_not\_allowed, ticker\_taken, unknown\_player).

**Inputs needed from Cole**

- [ ] The three players' Access emails (phase 3)
- [ ] Tiingo API key in the server .env (phase 4)
- [ ] Date of the first week (before going live)
- [ ] Domain (jongstocken.com, decided 2026-12-03) and Cloudflare Access setup (phase 9; steps in context/DEPLOY.md)

## Build phases

Ten phases, one at a time; each ends with passing tests, a CHANGELOG entry, and manual test steps a developer runs before the next one starts. Phases 0–8 are the backend foundation.

| # | Phase | Done when |
| --- | --- | --- |
| 0 | Repo + workflow: GitHub repo, context/ folder with this plan as PLAN.md and RULES.md, CLAUDE.md, .env.example, uv, ruff, pytest, CI | CI runs green on an empty test |
| 1 | Skeleton: FastAPI app, config, /health, Docker Compose with Postgres, Alembic baseline | `docker compose up` → /health returns ok; health test passes |
| 2 | Trading calendar + weeks (pure): week edges, lock time, holidays, month key | Tests cover MLK Day, Thanksgiving week, a week crossing months |
| 3 | Database: all eight tables, migrations, seed three players with their Access emails | Migrate up/down cleanly; repository tests on a test database |
| 4 | Price provider: interface, Tiingo client, fake provider, ticker validation, caching, rate limiter, check free intraday access and any monthly ticker limit | Recorded-response tests; no live API calls in tests; rejects an ETF |
| 5 | Pick submission: service + endpoint, player from the Access email, lock, one pick each, no duplicates | Tests for edit-before-lock, refused-after-lock, unknown email refused, missing list |
| 6 | Scoring (pure): weekly return, ties, missed = loss, 3 monthly + 3 overall metrics | Table-driven tests with hand-checked numbers, incl. a split week and a stock that stops trading mid-week |
| 7 | Jobs: fetch, lock, finalize, reconcile; CLI to open the first week, recompute, rename or delist a ticker | Frozen-time tests run a full fake week end to end; reruns change nothing |
| 8 | Standings + portfolios endpoints | A seeded 5-week history returns the expected tables |
| 9 | Deploy to the L480 behind Cloudflare Tunnel and Cloudflare Access on the new domain | Friends sign in through Access and hit /health and /docs from their phones; a stranger is blocked |

After phase 9: frontend (separate plan), then optional extras such as accounts or reminders.

## Deployment

It runs as three Docker containers on the ThinkPad L480, reachable only through Cloudflare Tunnel, matching the home lab's existing setup.

- **Containers:** db (Postgres), api (FastAPI), worker (jobs), each restarting on boot.
- **Network:** the api binds to 127.0.0.1 only and the db publishes no port in prod (`docker-compose.prod.yml`); the tunnel maps jongstocken.com to the api, and Cloudflare Access lets in only the three of you (/docs included). Step-by-step: context/DEPLOY.md.
- **Secrets:** Cole's Tiingo key and the database password live in a server-only `.env`, never in Git.
- **Backups:** nightly `pg_dump`. Blocked until the external SSD works on the L480 (needs a powered USB hub); until then, keep dumps on the laptop's disk and copy them off the machine nightly (for example, a private cloud folder). Picks, rollovers and participants are the only data that can't be rebuilt from prices.
- **Footprint:** about 300–500 MB of RAM for all three, comfortable on 8 GB alongside other services.
- **Updates:** pull main, `docker compose up -d --build`; migrations run on api start, and the worker waits until the api reports healthy.

## Decisions log

All open items were settled on Dec 3, 2026; the domain is deferred to phase 9.

| Item | Decision |
| --- | --- |
| Missed pick | Gets the week's worst submitted return; all three missing = void week |
| Duplicate picks | Not allowed; the later submitter picks again |
| Pick visibility | Visible as soon as submitted; it's a friendly game |
| Submission window | From the previous week's lock to this week's lock (normally Monday close to Monday close) |
| Real-portfolio buy price | Every $1 modeled as bought at the week's first open |
| Mid-week numbers | Every 15 min if the free tier allows without hitting limits; else once a day |
| Site access | Cloudflare Access for the three of you; keeps the free data license's internal-use rule, and your Access email identifies you (no PINs) |
| Ticker changes | Position follows the stock to its new ticker |
| Stock stops trading | Frozen as cash at last close; the picker may roll it into a new stock |
| Domain | jongstocken.com, on Cloudflare Registrar (decided 2026-12-03, phase 9) |
| CI | GitHub Actions: lint + tests on every push |
| Tiingo keys | Cole's key runs production; Jon and Aditya can use their own free keys for local testing |
| AI tools | All three use Claude; CLAUDE.md is the entry point, AGENTS.md kept as a fallback |

**Out of scope for v1:** frontend, user accounts, notifications/texts, real-time prices (15-minute snapshots only, if free), dividends, ETFs and crypto, backfilling past weeks.
