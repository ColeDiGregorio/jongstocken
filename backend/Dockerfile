# Stage 1: build the frontend (frontend/, passed in as the "frontend" build context by
# docker-compose.yml) to static files.
FROM node:24-alpine AS web
WORKDIR /web
COPY --from=frontend package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY --from=frontend index.html vite.config.ts tsconfig.json ./
COPY --from=frontend public ./public
COPY --from=frontend src ./src
RUN npm run build

# Stage 2: the api + worker image. The api serves the frontend from ./static.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Install dependencies first (cached layer), then the app code.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project

COPY . .
COPY --from=web /web/dist ./static

RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
# On api start: prod settings check, migrations, seed the players, then the server.
CMD ["sh", "-c", "python -m app.startup_check && alembic upgrade head && python -m app.db.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
