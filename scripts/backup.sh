#!/usr/bin/env bash
# Sauvegarde d'A.I.D.E (base + documents des factions + schematics), avec
# rotation. À lancer à la main ou depuis cron : voir le README, section
# « Sauvegardes ». Usage : scripts/backup.sh [--dest DOSSIER]
# Prérequis : backend/.venv, backend/app/config/database.ini et pg_dump.
# Codes de sortie : 0 ok, 1 pg_dump absent ou en échec, 2 configuration, 3 archive.
set -euo pipefail
cd "$(dirname "$0")/../backend"
if [ -f .venv/Scripts/activate ]; then
  source .venv/Scripts/activate
elif [ -f .venv/bin/activate ]; then
  source .venv/bin/activate
else
  echo "backend/.venv est introuvable." >&2
  exit 2
fi
python -m scripts.backup "$@"
