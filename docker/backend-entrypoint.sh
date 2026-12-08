#!/bin/sh
# Entrypoint of the backend containers: development (compose.yaml, docker/
# backend.Dockerfile) and production (compose.prod.yaml, docker/Dockerfile).
set -eu

# Files written by the server (documents, schematics, backups, database.ini)
# are not readable by other users, whatever the Docker daemon's umask.
umask 027

# database.ini for the compose database, at the path given by AIDE_DATABASE_INI
# (read by app/database/database.py instead of app/config/database.ini).
mkdir -p "$(dirname "$AIDE_DATABASE_INI")"
cat > "$AIDE_DATABASE_INI" <<EOF
[postgresql]
host=${POSTGRES_HOST}
port=${POSTGRES_PORT}
database=${POSTGRES_DB}
user=${POSTGRES_USER}
password=${POSTGRES_PASSWORD}
EOF
chmod 600 "$AIDE_DATABASE_INI"

if [ ! -d documents/maps ]; then
    echo "documents/maps is missing: creating it empty (the map pages will be blank)."
    mkdir -p documents/maps
fi

# Migrations only when starting the server, not for one-off commands such as
# "docker compose run --rm backend pytest".
if [ "${1:-}" = "fastapi" ]; then
    alembic upgrade head
fi

exec "$@"
