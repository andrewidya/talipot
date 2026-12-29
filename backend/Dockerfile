# syntax=docker/dockerfile:1

FROM python:3.14-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

RUN apt-get update \
    && apt-get install --no-install-recommends -y build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.14-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

RUN groupadd --system --gid 10001 talipot \
    && useradd --system --uid 10001 --gid 10001 --no-create-home talipot \
    && mkdir -p /app/.data/documents /app/.data/models \
    && chown -R talipot:talipot /app

COPY --from=builder --chown=talipot:talipot /app/.venv /app/.venv
COPY --chown=talipot:talipot talipot /app/talipot
COPY --chown=talipot:talipot alembic /app/alembic
COPY --chown=talipot:talipot alembic.ini /app/alembic.ini

USER 10001:10001
VOLUME ["/app/.data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"

ENTRYPOINT ["uvicorn", "talipot.main:app", "--host", "0.0.0.0", "--port", "8000"]
