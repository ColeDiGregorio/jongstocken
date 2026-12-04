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

Portfolios and standings are computed from these, never stored by hand.

## Weeks (domain/calendar.py)

- Each week is anchored on a calendar **Tuesday**; its trading days are the NYSE sessions from that Tuesday up to the next Tuesday.
- `start_date` / `end_date` = first / last of those sessions. Start price = open on `start_date`; end price = close on `end_date`.
- `lock_at` = close of the last session before `start_date` (normally Monday 4 PM ET; 1 PM on early closes; Friday when Monday is a holiday). Always the previous week's final close.
- `month_key` = YYYY-MM of `end_date`.
- `week_open_for_picks(at)` = first week whose lock is after `at`; `running_week(at)` = the one before it. At exactly `lock_at` the week is locked.
- The calendar covers 2020-01-01..2040-12-31 (fixed, so results never depend on today's date).

## Extension points

- **Price provider:** implement the provider interface in `providers/`; select it with `PRICE_PROVIDER`.
- **Tie rule** and **missed-pick penalty:** one small function each in `domain/`, each with its own tests.
- **New feature:** new router in `api/`, new service in `services/`, new tests.
