# Changelog

Every change gets an entry: date, phase or branch, what changed, and the parts it touched. Newest first.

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
