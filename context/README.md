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
