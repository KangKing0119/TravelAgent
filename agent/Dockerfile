ARG TRAVEL_DOCKERHUB_PREFIX=docker.io/
ARG TRAVEL_REGISTRY_PREFIX=

FROM ${TRAVEL_REGISTRY_PREFIX}ghcr.io/astral-sh/uv:0.11.32 AS uv-bin

FROM ${TRAVEL_DOCKERHUB_PREFIX}library/python:3.12-slim-bookworm AS base

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates libgomp1 \
    && rm -rf /var/lib/apt/lists/*

FROM base AS dependencies

COPY --from=uv-bin /uv /bin/uv
ENV UV_PYTHON_DOWNLOADS=0 \
    UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --python /usr/local/bin/python

FROM base

ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UVICORN_HOST=0.0.0.0 \
    UVICORN_PORT=8000 \
    CHECKPOINT_SQLITE_PATH=/app/data/checkpoints.sqlite3 \
    TRAVEL_MILVUS_URI=/app/data/guide-vectors.db
WORKDIR /app

RUN groupadd --gid 10001 travel \
    && useradd --uid 10001 --gid travel --create-home travel \
    && install -d -o travel -g travel /app/data
COPY --from=dependencies /app/.venv /app/.venv
COPY travel_agent /app/travel_agent

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['UVICORN_PORT'] + '/health', timeout=3).close()"]
CMD ["uvicorn", "travel_agent.main:app"]
