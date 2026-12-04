# syntax=docker/dockerfile:1

# --- Stage 1: Build & Verification ---
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

COPY app/ ./app/
COPY tests/ ./tests/
COPY scripts/ ./scripts/

# Compile bytecode & run unit tests during image verification if desired
RUN python -m compileall -q app

# --- Stage 2: Hardened Non-Root Runtime ---
FROM python:3.12-slim AS runtime

ARG APP_VERSION=1.0.0
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_NAME=ShopPulse \
    APP_VERSION=${APP_VERSION} \
    ENVIRONMENT=production \
    HOST=0.0.0.0 \
    PORT=8080 \
    DB_PATH=/data/shoppulse.db

# Create dedicated non-root user and writable data directory
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser \
    && mkdir -p /app /data \
    && chown -R appuser:appgroup /app /data

WORKDIR /app

COPY --from=builder --chown=appuser:appgroup /build/app ./app

USER appuser

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=2)"

CMD ["python", "-m", "app.server"]
