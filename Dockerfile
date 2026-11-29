# syntax=docker/dockerfile:1
# One image: Node builds the PWA, Python serves it + the API on port 3000.

# ---- 1. Build the PWA ----
FROM node:24-slim AS web
RUN npm install -g pnpm@12.23.0
WORKDIR /app/web
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

# ---- 2. Python runtime ----
FROM python:3.13-slim AS app
COPY --from=ghcr.io/astral-sh/uv:0.11.1 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PATH="/app/server/.venv/bin:$PATH"
WORKDIR /app/server

# Dependencies first (cached layer), then the project itself.
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY server/ ./
RUN uv sync --frozen --no-dev --no-editable && chmod +x scripts/start.sh

COPY --from=web /app/web/dist /app/web/dist
COPY fixtures/seed /app/fixtures/seed

ENV LAWTION_ENV=prod \
    LAWTION_STATIC_DIR=/app/web/dist \
    LAWTION_SEED_PATH=/app/fixtures/seed/demo.yaml \
    PORT=3000
EXPOSE 3000
RUN useradd --create-home --uid 10001 lawtion
USER lawtion
CMD ["scripts/start.sh"]
