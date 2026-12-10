# Production image (compose.prod.yaml): the backend serving the compiled
# frontend. Not used by the current Windows deployment (scripts/deploy.bat, scripts/start.bat).

# ---- frontend build ----
FROM node:26.14.0-slim@sha256:0266f6c9d930c7e62881a56f737231ea23fc02b0e96703da0784a09032f71389 AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- backend ----
FROM python:3.15.2-slim@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# pg_dump for scripts/backup.py (same major version as the db service).
# Debian only ships the client of its own PostgreSQL release, so it comes from
# the PostgreSQL project's apt repository (key bundled with postgresql-common).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates postgresql-common \
    && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
    && apt-get install -y --no-install-recommends postgresql-client-19 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

RUN useradd --system --uid 10001 --home-dir /srv aide

COPY --chown=root:root backend/ /srv/backend/
COPY --from=frontend --chown=root:root /build/frontend/build/ /srv/frontend/build/
COPY docker/backend-entrypoint.sh /usr/local/bin/aide-backend-entrypoint

# The code belongs to root and is read-only for the server. Writable folders
# only, each a volume in compose.prod.yaml (created here so that the volumes
# start empty and owned by the server's user).
RUN chmod 755 /usr/local/bin/aide-backend-entrypoint \
    && mkdir -p /srv/backend/documents/maps \
                /srv/backend/documents/AgeOfSteam/factions \
                /srv/backend/logs \
                /srv/data/schematics \
                /srv/data/previews \
                /srv/backups \
    && chown aide:aide /srv/backend/documents/AgeOfSteam/factions \
                       /srv/backend/logs \
                       /srv/data/schematics \
                       /srv/data/previews \
                       /srv/backups

USER aide
WORKDIR /srv/backend
EXPOSE 8000
ENTRYPOINT ["aide-backend-entrypoint"]
CMD ["fastapi", "run", "main.py", "--host", "0.0.0.0", "--port", "8000"]
