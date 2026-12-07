# Development image of the backend (see compose.yaml). Not used in production.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# git: some tests read the tags of the repository (mounted read-only by compose).
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

# Only the requirements are copied: the code is mounted by compose.
COPY backend/requirements.txt backend/requirements-dev.txt /tmp/requirements/
RUN pip install --no-cache-dir -r /tmp/requirements/requirements-dev.txt

COPY docker/backend-entrypoint.sh /usr/local/bin/aide-backend-entrypoint
# main.py mounts ../frontend/build/client/assets: an empty folder lets it start
# (in development the pages come from the Vite dev server).
RUN chmod 755 /usr/local/bin/aide-backend-entrypoint \
    && mkdir -p /srv/frontend/build/client/assets

WORKDIR /srv/backend
EXPOSE 8000
ENTRYPOINT ["aide-backend-entrypoint"]
CMD ["fastapi", "dev", "main.py", "--host", "0.0.0.0", "--port", "8000"]
