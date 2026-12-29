FROM node:24-slim AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
# The type check covers the tests, which read the shared formula cases.
COPY packs/ /src/packs/
RUN npm run build

FROM python:3.12-slim-trixie
# pg_dump and pg_restore must be the same major version as the database in compose.yaml.
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client-17 && rm -rf /var/lib/apt/lists/*
COPY server/pyproject.toml /src/server/
COPY server/relay/ /src/server/relay/
RUN pip install --no-cache-dir /src/server && rm -rf /src
COPY packs/ /app/packs/
COPY flights/events.jsonl.gz /app/
COPY --from=web /src/web/dist/ /app/web/
RUN useradd --uid 10001 relay && mkdir -m 700 /backups && chown relay /backups
USER relay
WORKDIR /app
ENV PYTHONUNBUFFERED=1 RELAY_PACKS_DIR=/app/packs RELAY_WEB_DIST=/app/web RELAY_BACKUP_DIR=/backups
EXPOSE 5300
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD \
  ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5300/api/health', timeout=4)"]
# One process on purpose: request limits are counted in memory.
CMD ["uvicorn", "relay.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "5300"]
