# Architecture

The source of truth for anything here is [PLAN.md](PLAN.md). This file is the map; it grows as phases land.

## Layers

```
api/        HTTP only: parse request, call a service, shape the response. One router file per feature.
services/   Use cases (submit pick, fetch prices, finalize week). Orchestrates domain + db + providers.
domain/     PURE game logic: trading calendar, week edges, scoring, standings. No db, network, clock or env.
providers/  Price source interface + Tiingo client + fake provider. Swappable.
db/         SQLAlchemy models, session, repositories.
jobs/       APScheduler tasks run by the worker container. Idempotent; they call services.
cli.py      Admin: open first week, recompute, refetch, rename/delist ticker.
```

Dependencies point inward: `api`, `jobs`, `cli` → `services` → `domain`, `db`, `providers`. Nothing imports from `api`. `domain` imports nothing from the app.

## Runtime

Docker Compose with three containers: `db` (Postgres 16), `api` (FastAPI), `worker` (APScheduler). All time logic in America/New_York; storage in UTC.

## Data model (facts only)

| Table | Holds |
| --- | --- |
| participants | The three players and their Access emails |
| weeks | Week edges, lock time, month key, status (open → locked → final / void) |
| securities | Allowed tickers; active / renamed (→ successor) / delisted |
| picks | One per (week, participant); unique (week, security) |
| pick_history | Every pick change before the lock |
| daily_prices | Raw open/close + split factor per (security, date) |
| rollovers | Frozen cash moved into a new stock |
| week_results | Written at finalize; recomputable any time |
| live_quotes | Display cache (not a fact): latest intraday price per stock, from snapshot_live |
| research_views | Research section only (not a fact): shared recently viewed stocks, one row per ticker |
| watchlist_items | Research section only (not a fact): each player's own watchlist, primary key (participant, ticker), at most 25 |
| wheel_picks | The Wheel (WHEEL_PLAN.md): its random stock per week (a fact: the spin), plus its prices and return (derived, NULL until scored). The game never reads it |
| wildcard_rules | The Wildcard (WILDCARD_PLAN.md): the week's restriction (kind, params, label, drawn_at). A fact. The game never reads it |
| wildcard_picks | The Wildcard: each player's stock and wager (0–5) and what Finnhub said (`check`), facts; prices and return derived (NULL until scored, and for a pick not entered). Unique (week, participant) and (week, security); refers to `wildcard_rules` |
| wildcard_pick_history | The Wildcard: every stock or wager change before the lock |

Portfolios and standings are computed from the facts, never stored by hand.

Schema details worth knowing (`backend/app/db/models.py`, migration `0002`):

- **participants.email** is stored lower case (database check), unique; lookups lower-case the input. Players are seeded on api start from `PLAYER_EMAIL_*` in `.env` (`app/db/seed.py`), so real emails stay out of Git.
- **weeks.month_key** must equal `to_char(end_date, 'YYYY-MM')` (database check). status ∈ open/locked/final/void.
- **securities**: only one *active* row per ticker (partial unique index), so a recycled ticker can get a new row after the old one is delisted. Tickers are upper case. `renamed` requires `successor_id`.
- **pick_history**: the first submission is logged too, with `old_security_id` = NULL.
- **rollovers**: a position rolled more than once has several rows for the same `from_pick_id`; the latest `rolled_on` is what it holds now. `start_price` is NULL until the buy-day open is stored (migration `0004`).
- **week_results**: prices and `return_pct` are NULL for a missed pick; `effective_return_pct` is NULL only in a void week. Game rules (who can win) are *not* enforced in the database — they live in `domain/` so they stay swappable.
- **Repositories** (`app/db/repositories.py`) flush but never commit; the caller owns the transaction. Uniqueness violations surface as `IntegrityError` for services to translate.

## Weeks (domain/calendar.py)

- Each week is anchored on a calendar **Tuesday**; its trading days are the NYSE sessions from that Tuesday up to the next Tuesday.
- `start_date` / `end_date` = first / last of those sessions. Start price = open on `start_date`; end price = close on `end_date`.
- `lock_at` = close of the last session before `start_date` (normally Monday 4 PM ET; 1 PM on early closes; Friday when Monday is a holiday). Always the previous week's final close.
- `month_key` = YYYY-MM of `end_date`.
- `week_open_for_picks(at)` = first week whose lock is after `at`; `running_week(at)` = the one before it. At exactly `lock_at` the week is locked.
- The calendar covers 2020-01-01..2040-12-31 (fixed, so results never depend on today's date).

## Prices and tickers (phase 4)

- `providers/base.py`: the `PriceProvider` interface (`daily_bars`, `ticker_meta`, `supported_tickers`, `live_quotes`) and its errors (`TickerNotFoundError`, `RateLimitedError`, `ProviderError`). `providers/tiingo.py` and `providers/fake.py` implement it; `get_provider()` picks one from `PRICE_PROVIDER` (one per process, so one rate limiter).
- Tiingo JSON is parsed with `parse_float=Decimal`: prices never pass through float.
- `providers/rate_limit.py`: rolling last-hour / last-24h caps (`TIINGO_HOURLY_CAP`, `TIINGO_DAILY_CAP`), in memory per process. Hitting a cap raises `RateLimitedError` with `retry_after`; nothing is sent.
- `domain/tickers.py` (pure): `normalize_ticker` (BRK.B → BRK-B) and `rejection_reason` (the allowed-ticker rule).
- `services/tickers.py`: `sync_supported_tickers` loads allowed listings into securities (never deactivates rows); `check_ticker` = is there an active securities row.
- `services/prices.py`: `ensure_daily_prices` — daily_prices is the cache; only trading days not yet stored are fetched, in one request.
- Fake provider: exact bars for tests; deterministic synthetic prices for any listed ticker in dev.
- Tests: recorded Tiingo responses in `tests/fixtures/tiingo/` (re-record with `scripts/record_tiingo_fixtures.py`), served through respx. `tests/conftest.py` blocks any non-loopback connection and strips app settings from the environment.

## API and picks (phase 5)

- Routers in `api/` (`participants`, `weeks`, `picks`, `tickers`) are mounted under `/api/v1`; every one needs a known player. `/health` needs none.
- **Identity** (`api/deps.py: current_player`): an email matched case-insensitively to an *active* participant. With `CF_ACCESS_TEAM_DOMAIN` + `CF_ACCESS_AUD` set (always in prod, phase 9), the email comes from Access's signed JWT (`Cf-Access-Jwt-Assertion`, checked by `api/access.py`: RS256, the team's published keys, issuer, AUD tag, expiry); the plain email header is then ignored; missing token 401 `not_signed_in`, bad token 401 `invalid_access_token`. Without them (local dev), the `Cf-Access-Authenticated-User-Email` header, and a request without it acts as `DEV_USER_EMAIL`. Unknown or inactive email: 403 `unknown_player`.
- **Errors** (`api/errors.py`): services raise `services/errors.py` kinds (not found 404, not allowed 403, conflict 409, invalid input 422), each with a code and message; the api turns them, validation errors and unknown routes into `{"code", "message"}`.
- **Clock:** routes get "now" from the `get_now` dependency; services take `now` as an argument. Tests override it or use time-machine.
- **Pick window** (`services/weeks.py: check_accepting_picks`): a week takes picks while it is `week_open_for_picks(now)` and its status is `open`. At or after `lock_at` (or once the lock job set another status): 409 `pick_locked`. Before the previous week's lock: 409 `week_not_open`.
- **Submit** (`services/picks.py: submit_pick`): own pick only (403 `not_your_pick`); ticker must be an active securities row (422 `invalid_ticker` / `ticker_not_allowed`); a stock another player holds that week: 409 `ticker_taken`. A race on the unique (week, security) index is caught in a savepoint and reported the same way. Resubmitting your current stock changes nothing.
- **Week view:** everyone's picks plus `missing` (active players without a pick). `/weeks/current` is the week taking picks now; 404 `no_current_week` until it has been opened. Times are returned in America/New_York.

## Scoring (phase 6, all pure in domain/)

- `scoring.py`: `pick_return(bars, week_days, last_trade_date)` = C_end × Π split(start+1..end) / O_start − 1, rounded to 8 places (stored precision; winners are judged on the rounded value). A stock that stopped trading ends its week at its last close; bars after `last_trade_date` (Tiingo's stale bar) are ignored. Any needed day without a bar raises `MissingPriceError` (never silently skips a split). `score_week(participant_ids, picks)` applies the two rules below and gives each player an effective return, winner flag, and for a missed pick `credited_from` (whose pick they hold $1 of).
- `tie_rule.py: week_winners` — shared win. `missed_pick_rule.py: missed_pick_penalty` — worst submitted return, can't win, credited with $1 in the worst pick (lowest participant id if several tie for worst); no picks → void. Each is one swappable function with its own tests.
- `portfolio.py: position_value(legs, bars, as_of, amount)` — a position is a chain of legs (the pick's stock, then each rollover). Stopped stocks are cash at their last close until rolled; a rollover buys at its day's open.
- `standings.py` — `metrics` / `monthly_metrics` compute sum of weekly %, weekly wins and picks value vs dollars in from `ScoredWeek`s plus pre-computed pick values; `rank_by_sum`, `rank_by_wins` (tiebreak sum), `rank_by_picks_value`; tied players share a rank. Void weeks count for nothing.

## Jobs and admin CLI (phase 7)

- **Week life** (`services/lifecycle.py`): Cole opens the first week once (`cli.py open-first-week DATE`, refused if any week exists or its lock has passed). `lock_due_weeks(now)` locks every open week whose `lock_at` has passed and opens the week after it; after downtime it walks forward week by week (skipped weeks have no picks and finalize as void). Missing picks are just absent pick rows.
- **Finalize** (`services/results.py`): from 7:00 PM ET on a locked week's last day, fetch any missing price its picks need, score with `domain.scoring`, `replace_week_results`, status → final (void if nobody picked). A missing price → `NotReadyError`; the week stays locked and the hourly run retries. A pick whose stock stopped before the week started counts as missed. `recompute_all` rescores every final/void week from stored prices only and reports which changed.
- **Prices** (`services/prices.py`, `services/fetching.py`): `price_needs` = running picks (fetched first) + every held position (each pick's stock and its rollovers, from the buy day). Each stock costs at most one request per run (only unstored days); a run stops at `FETCH_BATCH` (25) requests or when the rate limiter refuses, and the next batch carries on. Never asks for a day before its close (`calendar.last_closed_session`).
- **Renames**: `rename OLD NEW` marks OLD `renamed` → NEW. `security_chain` walks every row the stock has had; `stored_bars` reads across all of them (older row wins a duplicate day), new days are fetched under the newest ticker.
- **Stopped stocks**: reconcile flags a held stock whose last two trading days failed (no bar, or Tiingo's stale bar: volume 0 repeating the previous close; volume is read from the provider, since it isn't stored). Flags are derived each run (worker log at WARNING, `cli.py flags`), never stored. `delist TICKER LAST_DAY` sets `last_trade_date` and `final_price`; bars after it are ignored everywhere, and it lists open-week picks that must be changed before the lock.
- **Live prices** (`services/live.py`): in market hours, one IEX request for every running pick, upserted into `live_quotes`.
- **Runner** (`jobs/runner.py`): each job is `(session, provider, now) -> result | None` (None = nothing to do now, e.g. not a trading day), run in its own transaction. `jobs/worker.py` schedules them with APScheduler in America/New_York and runs lock + finalize once on start to catch up. `cli.py run JOB` runs one by hand.
- **CLI** (`app/cli.py`, `python -m app.cli`): open-first-week, sync-tickers, weeks, run, flags, rename, delist, refetch (overwrite stored bars; then recompute), recompute. Errors print `error <code>: <message>` and exit 1.

| Job | Schedule (ET) | Acts when |
| --- | --- | --- |
| snapshot_live | every 15 min, 9 AM–4 PM, Mon–Fri | market open |
| lock_week | 1:00 PM and 4:00 PM, Mon–Fri | an open week's lock_at has passed |
| fetch_prices | 6:00 PM, then 7:30–10:30 PM batches, Mon–Fri | trading day |
| reconcile | 6:30 PM, Mon–Fri | trading day |
| finalize_week | hourly | a locked week's last day, from 7:00 PM |
| spin_wheel | hourly at :05 | a locked week the Wheel hasn't spun |
| score_wheel | hourly at :10 | a final or void week with a spin and no Wheel return |
| draw_wildcard | hourly at :05 | a week taking picks (open, before its lock) without a Wildcard rule |
| score_wildcard | hourly at :15 | a final week with an entered Wildcard pick and no return |

## The Wheel (WHEEL_PLAN.md, W1–W4)

- A random-stock benchmark beside the game: it never wins or ranks. Table `wheel_picks` (migration 0007), one row per week; no participant row. The game's scoring, standings and portfolios never read it.
- `domain/wheel.py: spin(pool, rng)`: a fair draw from the sorted pool. `services/wheel.py` passes `RNG = secrets.SystemRandom()` (tests replace it).
- **Spin** (`spin_due_weeks`, job `spin_wheel`): every locked week without a row. Pool = `repo.active_security_ids` minus the week's picks (and their current tickers). A drawn stock must have a bar with volume on each of the 5 trading days before the lock day (`check_window`, one provider request, nothing stored); else draw again, at most `MAX_TRIES` (5) per run. A provider error stops the run and saves nothing. Final weeks are spun only by `cli.py spin WEEK_ID` (`spin_by_hand`).
- **Result** (`score_wheel`, job): once the week is final or void, fills its prices, then `pick_return` from stored bars into `start_price`, `end_price`, `return_pct`. A stock that stopped before the week leaves it NULL (sat out). `rescore_all` (cli.py recompute) rebuilds from stored prices.
- **Prices:** `price_needs` adds the Wheel's stocks (running with the running picks; held forever after, void weeks included). `running_securities` adds its running stock for live quotes.
- **Reading it** (W2, `services/wheel_board.py`): `wheel_week` (the `wheel` block in week views and weekly standings: waiting / spun / sat_out / no_spin), `week_outcomes` (each player's `vs_wheel`), `wheel_scoreboard` (overall or a month; pure `domain/wheel.py: versus`, `scoreboard` on effective returns), `wheel_portfolio` (`WheelPosition`s valued by `services/valuation.value_positions`, which takes anything with `key`, `legs`, `bought_on`). Router `api/wheel.py`: `/wheel/scoreboard`, `/wheel/portfolio`; and for the Wheel page's slot machine (W4, `services/wheel_machine.py`): `/wheel/pull` (a random stock just for fun, never stored) and `/wheel/reel` (tickers for the reels). `/weeks/running` adds the Wheel's return so far (`running._row` with no participant).

## The Wildcard (WILDCARD_PLAN.md, WC1)

- An optional side game beside the weekly pick. Tables `wildcard_rules`, `wildcard_picks`, `wildcard_pick_history` (migration 0008). The game's lock, finalize, scoring, standings and portfolios never read them and never wait for them; `lifecycle.py` and `results.py` don't know it exists.
- `domain/wildcard.py` (pure): `Rule(kind, params, label)`; `count_tickers` / `candidate_rules` (ticker rules need 150 active allowed stocks; sector and market-cap rules only with Finnhub); `draw(rules, last_kind, rng, exclude)` (a kind first, never last week's unless nothing else is left, then a rule); `fits(rule, ticker, profile)` (`ticker_letters`: BRK-B → BRK; `SECTOR_GROUPS` maps Finnhub's `finnhubIndustry`; `CAP_BANDS` in dollars).
- `domain/wildcard_points.py` (pure): `places` (1, 1, 3), `wildcard_points` (1st +wager, last = place equal to the number of entrants −wager, else 0; under 2 entrants 0), `regular_points` (+5/+3/+1, missed 0), `wildcard_season`, `regular_season` (shared ranks). Points are computed on request, never stored, and never added together.
- `services/wildcard.py`: `draw_due_weeks` (job `draw_wildcard`; `finnhub_configured()` from `FINNHUB_API_KEY`; `RNG = secrets.SystemRandom()`, tests replace it), `reroll` (`cli.py wildcard reroll WEEK_ID`: open week, before the lock, no Wildcard picks), `entries` (entered = regular pick not missed in `week_results`, Wildcard stock didn't stop before the week; so a void week has none), `score_due_weeks` (job `score_wildcard`: fetches missing prices, `pick_return` into the pick; a missing price only delays the Wildcard), `rescore_all` (`cli.py recompute`), `week_points` (places and points for one week: `waiting` / `scoring` / `scored`).
- **Prices:** `price_needs` adds running Wildcard stocks last (`Need.wildcard_only`), only while the week is locked; never held afterwards. `running_securities` adds them for live quotes.

- **API (WC2)**, router `api/wildcard.py`: `PUT /weeks/{id}/wildcard/{participant_id}` (`services/wildcard_picks.py: submit_wildcard`: own pick, same window as picks, rule drawn, regular pick first, wager 0–5, allowed, not another player's Wildcard, fits; sector and market-cap rules ask `Research.company` (the profile cache) and save what it said in `wildcard_picks.check`; a wager-only change keeps it), `GET /wildcard/check` (the picker), `GET /wildcard/season/{year}` (`services/wildcard_board.py: season`). Week views carry a `wildcard` block (`wildcard_board.wildcard_week`; `/weeks/running` adds returns so far through `running.live_row`). Standings never read any of it.
- **Frontend (WC3):** page `/wildcard` (`screens/Wildcard.tsx`, from `/wildcard/season/{year}`), a Wildcard card on This week and on a week's detail page; display only, apart from the running week's places so far (`lib/wildcard.ts: placesSoFar`, provisional, like the Wheel's Ahead / Behind).

## Standings, portfolios and rollovers (phase 8)

- Routers `api/standings.py` and `api/portfolios.py`, under `/api/v1`, any known player. Returns and dollars are decimal strings (never floats); returns are fractions (0.05 = +5%).
- **Valuation** (`services/valuation.py`): a position = one pick held forever (the pick's stock from its week's first open, then each rollover); `held_positions` = picks of locked and final weeks, minus picks whose stock stopped before their week (never bought). `value_positions` values everything in one answer at one close, `valued_as_of`: the latest trading day up to the one asked for on which every needed price is stored (it steps back past any missing bar). Positions bought after it are listed as `not_yet_priced`. Values are rounded to 8 places.
- **Standings** (`services/standings.py`): only final and void weeks count, read from `week_results`. Weekly = one finalized week (409 `week_not_final` before then). Monthly = weeks whose `month_key` matches, picks valued at the month's last trading day (the latest stored close while it runs). Overall = all weeks, valued now. A missed pick's credited $1 is worked out again with `missed_pick_penalty` on the stored returns. Ranking is `domain/standings.py`.
- **Portfolios** (`services/portfolios.py`): personal ($1 per pick) and shared ($3 per pick, only stocks someone actually picked). Status per position: `held`, `cash` (stopped; can be rolled), `rolling` (cash until the rollover's open).
- **Rollovers** (`services/rollovers.py`): own position only; its current stock must have stopped trading; the new ticker must be allowed. Bought at the next market open (`next_open_day`); saved with `start_price` NULL, which `fetch_needed_prices` fills in (`fill_rollover_prices`) once that open is stored.

## Research section (RESEARCH_PLAN.md)

- Separate from the game: the game never reads Finnhub, `research_views` or `watchlist_items`; Research reads `securities` only (search, "allowed" badge, allowed-only earnings).
- `providers/finnhub.py`: `FinnhubClient` (key in the `X-Finnhub-Token` header, Decimal JSON, 30 s timeout) and `WindowLimiter` (50 calls a minute, 20 a second, in memory). Not a `PriceProvider`.
- `services/research_live.py` (R7): `LivePrices`, one Finnhub websocket per api process on the event loop, opened on the first viewer and closed a minute after the last; viewers `join`/`leave` with tickers (union subscribed, at most 50) and read `latest(ticker)`. Reconnects with backoff. The key is in the socket URL (Finnhub refuses the header), which is never logged. `/research/live` streams from it and closes its database session first. `get_live` gives one per process; tests override it and `get_live_timing`.
- Finnhub symbols: `finnhub_symbol` (BRK.B) for most endpoints and the websocket; `sec_symbol` (BRK-B) for filings, insider trades, insider sentiment and reported financials.
- `services/research.py`: `Research` = client + `TtlCache` (per endpoint TTLs, `TTL`); on a Finnhub failure or our cap, the last answer is served with `freshness.stale = true`, otherwise 503 (`research_busy`, `research_unavailable`). No key → 503 `research_not_configured`; prod only warns at start. Finnhub percentages become fractions; market caps become dollars; times are ET.
- `api/research.py`: `/api/v1/research/...` (search, recent, stocks/{ticker} + stats, analysts, news, peers, insiders, insider-sentiment, financials, filings, live (Server-Sent Events), watchlist (GET; PUT/DELETE `/{ticker}`, your own list, never calls Finnhub), market, indexes (the market strip: SPY, DIA, QQQ, USO quotes from the shared quote cache), calendar/weeks, calendar/earnings, calendar/ipo). The game frontend reads Research in two places: This week asks `calendar/earnings` for the open and running weeks to badge picks that report, and the market strip on every page asks `indexes` and `live` (both ignore any error). `calendar/weeks` gives this game week and the two after it as Tue..Mon spans from `domain/calendar` (no key, no database), so the Research calendar and the game agree on what a week is. `get_research` gives one `Research` per process; tests override it.
- Search: our `securities` first (ticker prefix; names are empty since Tiingo's list has none); under 5 hits, Finnhub's `/search` adds name matches for allowed stocks. A Finnhub failure never fails search.
- Tests: recorded responses in `tests/fixtures/finnhub/` (re-record with `scripts/record_finnhub_fixtures.py`, about 25 calls).

## Extension points

- **Price provider:** implement the provider interface in `providers/`; select it with `PRICE_PROVIDER`.
- **Tie rule** and **missed-pick penalty:** one small function each in `domain/`, each with its own tests.
- **New feature:** new router in `api/`, new service in `services/`, new tests.

## Deployment (phase 9)

- Runbook: [DEPLOY.md](DEPLOY.md). The L480 runs the same `docker-compose.yml` plus `docker-compose.prod.yml` (no db port, api on 127.0.0.1 only, log rotation), chosen by `COMPOSE_FILE` in the server's `.env`.
- `app/startup_check.py` runs first in the api container and when the worker starts: in prod it refuses to start without the Access settings, `PRICE_PROVIDER=tiingo` and a Tiingo key, and warns about placeholder player emails.
- Backups: `deploy/backup.sh` (pg_dump custom format, keeps 14 days, optional rclone copy) on a systemd timer (`deploy/systemd/`). `deploy/check_access.sh HOST` checks from outside that every path asks for an Access login.

## Frontend (quick v1)

- `frontend/`: React 19 + Vite + TypeScript (strict), React Router, TanStack Query, self-hosted Inter. `src/api/` (types + one fetch client; Access redirects become a "sign-in expired" state), `src/components/ui/` (design system), `src/components/charts/`, `src/screens/`, `src/lib/format.ts` (display formatting only), `src/lib/players.ts` (colors by participant id).
- Served by the api: `api/frontend.py` turns any GET 404 outside `/api/` into the built file or index.html, so app routes work on reload and API clients still get JSON 404s. Same origin, so Cloudflare Access covers it with no CORS.
- Build: the Dockerfile's `web` stage (node:24-alpine) builds `frontend/` (the `frontend` build context in docker-compose.yml) and copies `dist/` to `/app/static`.
- New endpoints: `GET /api/v1/me`; `GET /api/v1/weeks/running` (`services/running.py`): the locked week in play, each pick's return so far from the latest stored close (via `domain.scoring.pick_return`), moved by the latest live quote when newer. Display only; official results still come from finalize_week.
