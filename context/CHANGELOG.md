# Changelog

Every change gets an entry: date, phase or branch, what changed, and the parts it touched. Newest first.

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
