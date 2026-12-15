#!/usr/bin/env bash
# SessionStart hook, cloud sessions only (CLAUDE_CODE_REMOTE=true): make a
# fresh clone ready for scripts/dev/check.sh, as a developer's machine is.
#
#   cloud_setup.sh env      (blocking, a few seconds) settings for the tests:
#                           a throwaway database.ini, a SECRET_KEY, and a local
#                           PostgreSQL on port 5433 with the aide_test database
#   cloud_setup.sh install  (in the background) backend/.venv and
#                           frontend/node_modules, when missing
#
# Does nothing on a developer's machine. Every step is skipped when already
# done, so a resumed session costs nothing. Log: /tmp/aide-setup.log.
# Never touches a real database: the server it starts lives in /tmp and only
# holds the test databases.

[ "${CLAUDE_CODE_REMOTE:-}" = true ] || exit 0
root=${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}
log=/tmp/aide-setup.log
exec 3>&1 >>"$log" 2>&1
echo "== $(date -Is) cloud_setup.sh $1"

setup_env() {
  # Settings file of the application: must parse, never used by the tests.
  local ini=/tmp/aide-database.ini
  [ -f "$ini" ] || printf '[postgresql]\nhost=localhost\nport=5433\ndatabase=aide\nuser=aide\npassword=aide\n' >"$ini"
  if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
    {
      echo "export AIDE_DATABASE_INI=$ini"
      echo "export SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
    } >>"$CLAUDE_ENV_FILE"
  fi

  # PostgreSQL for the tests, the newest version installed.
  if python3 -c 'import socket; socket.create_connection(("localhost", 5433), 1)' 2>/dev/null; then
    echo "PostgreSQL already answers on 5433"
    return
  fi
  local bin
  bin=$(ls -d /usr/lib/postgresql/*/bin 2>/dev/null | sort -V | tail -1)
  if [ -z "$bin" ] || ! id postgres >/dev/null 2>&1; then
    echo "No PostgreSQL server installed: tests will be skipped"
    return
  fi
  local data=/tmp/aide-pg
  as_postgres() { if [ "$(id -u)" = 0 ]; then su postgres -c "$*"; else sh -c "$*"; fi; }
  if [ ! -d "$data/data" ]; then
    mkdir -p "$data" && chown postgres "$data" 2>/dev/null
    as_postgres "$bin/initdb -D $data/data -A trust -U aide" >/dev/null || return
  fi
  as_postgres "$bin/pg_ctl -D $data/data -o '-p 5433 -k $data' -l $data/log -w start" || return
  psql -h localhost -p 5433 -U aide -d postgres -qc "CREATE DATABASE aide_test" 2>/dev/null || true
  echo "PostgreSQL $(basename "$(dirname "$bin")") started on 5433"
}

install() {
  if [ ! -x "$root/backend/.venv/bin/python" ]; then
    python3 -m venv "$root/backend/.venv" &&
      "$root/backend/.venv/bin/pip" install -q -r "$root/backend/requirements-dev.txt" &&
      echo "backend/.venv installed" || {
      echo "backend/.venv install failed" >&3
      return 2
    }
  fi
  if [ ! -d "$root/frontend/node_modules" ]; then
    (cd "$root/frontend" && npm ci --silent --no-audit --no-fund) &&
      echo "frontend/node_modules installed" || {
      echo "npm ci failed in frontend/" >&3
      return 2
    }
  fi
  # check.sh compares with origin/main.
  git -C "$root" fetch -q origin main || true
}

case "${1:-}" in
  env) setup_env ;;
  install) install || exit 2 ;;
  *) echo "usage: cloud_setup.sh env|install" >&3; exit 1 ;;
esac
exit 0
