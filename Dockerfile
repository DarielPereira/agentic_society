# syntax=docker/dockerfile:1

# Stage 1: Official Litestream static binary (matches target arch automatically)
FROM litestream/litestream:0.3.13 AS litestream

# Stage 2: Build the Vite + React SPA bundle
FROM node:22-slim AS web-builder
WORKDIR /build/web

COPY web/package.json web/package-lock.json ./
RUN npm ci

COPY web/ ./
RUN npm run build

# Stage 3: Lean Python runtime serving FastAPI + built SPA + in-process scheduler + SQLite
FROM python:3.12-slim AS runtime

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates gosu \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
COPY --from=litestream /usr/local/bin/litestream /usr/local/bin/litestream

WORKDIR /app

# Install locked Python runtime dependencies first for clean Docker layer caching
COPY backend/pyproject.toml backend/uv.lock ./backend/
RUN uv sync --frozen --no-dev --no-install-project --directory backend

# Copy application code, config prompts, deploy scripts, and compiled SPA assets
COPY backend/src ./backend/src
RUN uv sync --frozen --no-dev --no-editable --directory backend \
    && rm -f /usr/local/bin/uv

COPY config ./config
COPY deploy ./deploy
COPY --from=web-builder /build/web/dist ./web/dist

# Create dedicated non-root runtime user and ensure LF + executable entrypoint
RUN groupadd --gid 1000 arena \
    && useradd --uid 1000 --gid arena --create-home --shell /usr/sbin/nologin arena \
    && sed -i 's/\r$//' /app/deploy/entrypoint.sh \
    && chmod +x /app/deploy/entrypoint.sh \
    && mkdir -p /data \
    && chown -R arena:arena /app /data

ENV PATH="/app/backend/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ARENA_HOST="0.0.0.0" \
    ARENA_PORT="8000" \
    ARENA_DB_PATH="/data/arena.db" \
    ARENA_WEB_DIST_DIR="/app/web/dist"

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('ARENA_PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health', timeout=4).read()" || exit 1

# Entrypoint fixes mounted volume ownership as root if needed, then drops to `arena` via gosu.
ENTRYPOINT ["/app/deploy/entrypoint.sh"]
