# Start here

This folder is the shared context for every AI tool and every contributor working on jongstocken.

Read in this order:

1. **[RULES.md](RULES.md)** — how work gets done. Read it fully before changing anything.
2. **[PLAN.md](PLAN.md)** — the build spec, current phase status, and decisions made during the build.
3. **[ARCHITECTURE.md](ARCHITECTURE.md)** — layers, data model, extension points.
4. **[DOS_AND_DONTS.md](DOS_AND_DONTS.md)** — quick checklist.
5. **[CHANGELOG.md](CHANGELOG.md)** — what changed recently and which parts it touched.
6. **[REDESIGN_PLAN.md](REDESIGN_PLAN.md)** — the active frontend v2 design spec ("Modern Financial Broadsheet": FT Salmon Paper / Warm Charcoal tokens, Fraunces / Source Sans 3 / IBM Plex Mono, Top Newspaper Masthead + `⌘K`, 4-tab phone nav, silent Wheel benchmark). Phases RD1–RD6 are done. (Legacy v1 spec and state contracts: **[DESIGN.md](DESIGN.md)**.)
7. **[DEPLOY.md](DEPLOY.md)** — running it on the L480 behind Cloudflare Tunnel + Access, backups, updates.
8. **[RESEARCH_PLAN.md](RESEARCH_PLAN.md)** — the Research section (Finnhub): a separate part of the site for looking up stocks. Phases R1–R7 are done and live.
9. **[WHEEL_PLAN.md](WHEEL_PLAN.md)** — the Wheel: a random-stock benchmark every week; tracks who lost to it. W1–W4 done and merged (PRs #26–#29).
10. **[WILDCARD_PLAN.md](WILDCARD_PLAN.md)** — the Wildcard: an optional side game each week (a random restriction, a pick that fits it, a 0–5 point wager) with its own page and season points. The game and Standings don't change. Plan approved 2026-12-18; WC1–WC3 done and merged (PRs #33–#35); deployed 2026-12-18.
11. **[KALSHI_PLAN.md](KALSHI_PLAN.md)** — the Kalshi section: paper picks from Jon's NBA model on their own page, uploaded automatically. The game never reads it. Approved by Cole; K1 done (PR #43), uploads off until K4. Cole's steps: **[KALSHI_FOR_COLE.md](KALSHI_FOR_COLE.md)**.

New contributors: start with **[../CONTRIBUTING.md](../CONTRIBUTING.md)** (setup, adding a feature, sending it to Cole) and **[HOW_IT_WORKS.md](HOW_IT_WORKS.md)** (a short tour of the code and where changes go).

## Everyday commands

All Python commands run from `backend/`:

```bash
cd backend
uv sync                      # install deps (creates .venv, uses Python 3.12)
uv run pytest                # tests
uv run ruff check .          # lint
uv run ruff format .         # format (CI runs `ruff format --check`)
```

Before you start: copy `.env.example` to `.env` at the repo root and fill in your own values. Never commit `.env`.

## Running with Docker

From the repo root (needs Docker running):

```bash
docker compose up -d --build     # db + api + worker; migrations run on api start
curl http://127.0.0.1:8000/health   # {"status":"ok","database":"ok"}
open http://127.0.0.1:8000/docs     # interactive API docs
docker compose logs -f api
docker compose logs -f worker   # scheduled jobs (times logged in UTC)
docker compose down              # stop (data kept in the pgdata volume)
```

## Trying the API locally

Load tickers and open the game's first week with the admin CLI (`DATE` = any day in the week, e.g. its Tuesday):

```bash
docker compose exec worker python -m app.cli open-first-week 2026-12-08
docker compose exec worker python -m app.cli --help    # weeks, run JOB, flags, rename, delist, refetch, recompute, spin, wildcard reroll
```

For a quick dev database, `docker compose exec api python -m scripts.dev_seed` loads tickers and opens whichever week takes picks right now, even if weeks already exist (refuses `ENV=prod`).

Standings and portfolios: `/api/v1/standings/weekly/{week_id}`, `/standings/monthly/2026-12`, `/standings/overall`, `/portfolios/{participant_id}`, `/portfolios/shared`, `/wheel/scoreboard`, `/wheel/portfolio`, `/wheel/pull`, `/wheel/reel`, `/wildcard/season/2026`, `/wildcard/check?ticker=AAPL` (all in /docs).

With `ENV=dev`, requests without an Access header act as `DEV_USER_EMAIL`; add `-H "Cf-Access-Authenticated-User-Email: <email>"` to act as another player.

## Frontend

React + Vite + TypeScript in `frontend/` (context/DESIGN.md). With the api running (`docker compose up -d`):

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api to :8000 (acts as DEV_USER_EMAIL)
npm run build      # typecheck + production build to dist/
npm test           # Vitest
```

In Docker the api image builds the frontend itself and serves it at http://127.0.0.1:8000/.

## Integration tests (real Postgres)

Tests in `backend/tests/integration/` skip unless `TEST_DATABASE_URL` is set, and refuse any database whose name doesn't end in `_test` (they drop and rebuild the schema). CI runs them against its own Postgres.

One-time local setup, with `docker compose up -d db` running:

```bash
set -a; . ./.env; set +a
docker compose exec db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "CREATE DATABASE jongstocken_test"
```

Then from `backend/`:

```bash
TEST_DATABASE_URL="postgresql+psycopg://$POSTGRES_USER:$POSTGRES_PASSWORD@localhost:5432/jongstocken_test" uv run pytest
```

## Tiingo and Finnhub fixtures

Tests never call Tiingo or Finnhub: they use recorded responses in `backend/tests/fixtures/tiingo/` and `backend/tests/fixtures/finnhub/`. To re-record them (responses contain no key):

```bash
cd backend
set -a; . ../.env; set +a
PYTHONPATH=. uv run python scripts/record_tiingo_fixtures.py     # about 7 requests on your Tiingo key
PYTHONPATH=. uv run python scripts/record_finnhub_fixtures.py    # about 25 requests; or name files to record just those
```

Research (the Finnhub part of the site) needs `FINNHUB_API_KEY` in `.env` (a free key from finnhub.io). Without it the site runs and the Research tabs say they're off. Live prices hold one Finnhub connection per key, so use your own key, not the server's.
