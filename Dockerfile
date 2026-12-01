# syntax=docker/dockerfile:1

# --- Stage 1: Build React panel ---
FROM node:24-slim AS frontend-build
WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# --- Stage 2: Python runtime + compiled panel ---
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" \
    FLOWPILOT_PANEL_DIR="/app/panel" \
    FLOWPILOT_STORAGE_DIR="/app/var/attachments" \
    FLOWPILOT_SEED_DIR="/app/seed/atlas" \
    FLOWPILOT_DEMO_SNAPSHOT="/app/seed/atlas/demo_snapshot.json"

COPY --from=ghcr.io/astral-sh/uv:0.6 /uv /usr/local/bin/uv

WORKDIR /app

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/seed ./seed
COPY backend/src ./src
RUN uv sync --locked --no-dev --no-editable

COPY --from=frontend-build /frontend/dist /app/panel
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh \
    && chmod +x /usr/local/bin/docker-entrypoint.sh \
    && useradd --create-home --shell /bin/sh flowpilot \
    && mkdir -p /app/var/attachments \
    && chown -R flowpilot:flowpilot /app

USER flowpilot

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "flowpilot.main:app", "--host", "0.0.0.0", "--port", "8000"]
