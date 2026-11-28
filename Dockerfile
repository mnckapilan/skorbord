# syntax=docker/dockerfile:1

# ---- Stage 1: build the web app ----
FROM node:24-slim AS web
WORKDIR /app/web
RUN npm install -g pnpm@12.18.0
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

# ---- Stage 2: Python runtime ----
FROM python:3.13-slim AS app
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app/backend

# Dependencies first (cached layer), then the project itself
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/ ./
RUN uv sync --locked --no-dev

COPY --from=web /app/web/dist /app/web/dist

ENV PATH="/app/.venv/bin:$PATH" \
    DATA_DIR=/data \
    STATIC_DIR=/app/web/dist \
    PORT=8000
EXPOSE 8000

# Single worker on purpose: the SSE broker lives in-process.
CMD ["sh", "-c", "exec uvicorn skorbord.app:app --host 0.0.0.0 --port \"$PORT\" --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
