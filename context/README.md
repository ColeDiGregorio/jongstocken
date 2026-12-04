# Start here

This folder is the shared context for every AI tool and every contributor working on jongstocken.

Read in this order:

1. **[RULES.md](RULES.md)** — how work gets done. Read it fully before changing anything.
2. **[PLAN.md](PLAN.md)** — the build spec, current phase status, and decisions made during the build.
3. **[ARCHITECTURE.md](ARCHITECTURE.md)** — layers, data model, extension points.
4. **[DOS_AND_DONTS.md](DOS_AND_DONTS.md)** — quick checklist.
5. **[CHANGELOG.md](CHANGELOG.md)** — what changed recently and which parts it touched.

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
docker compose up -d --build     # db + api; migrations run on api start
curl http://127.0.0.1:8000/health   # {"status":"ok","database":"ok"}
open http://127.0.0.1:8000/docs     # interactive API docs
docker compose logs -f api
docker compose down              # stop (data kept in the pgdata volume)
```

## Trying the API locally

Until phase 7's CLI exists, load tickers and open the week taking picks with the dev-only seed (refuses `ENV=prod`):

```bash
docker compose exec api python -m scripts.dev_seed
```

With `ENV=dev`, requests without an Access header act as `DEV_USER_EMAIL`; add `-H "Cf-Access-Authenticated-User-Email: <email>"` to act as another player.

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

## Tiingo fixtures

Tests use recorded Tiingo responses in `backend/tests/fixtures/tiingo/`. To re-record them (about 7 requests on your key; responses contain no key):

```bash
cd backend && PYTHONPATH=. uv run python scripts/record_tiingo_fixtures.py
```
