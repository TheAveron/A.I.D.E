#!/usr/bin/env bash
# Check what changed against origin/main: the same checks as the CI (workflow
# Tests), limited to what the change touches. Used by people, by Claude Code
# (skill /check, end-of-task hook) and by the CI itself (--full).
#
#   scripts/dev/check.sh            formatting, related tests, tsc, eslint, build
#   scripts/dev/check.sh --quick    the same without the frontend build
#   scripts/dev/check.sh --full     everything: whole test suite (-n auto), eslint .
#   scripts/dev/check.sh --fix      apply black, isort and eslint --fix instead of checking
#   --only backend|frontend         one side only (the CI runs one job per side)
#   --base REF                      compare with REF instead of origin/main
#
# Tests need PostgreSQL (docker compose up -d db, port 5433, or
# AIDE_TEST_DATABASE_URL). Without it they are reported as skipped, not failed,
# except in the CI (CI=true).
# Exit status: 0 when every check run passed, 1 otherwise.

set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
cd "$root" || exit 1

mode=targeted fix=0 quick=0 only="" base=origin/main
while [ $# -gt 0 ]; do
  case "$1" in
    --full) mode=full ;;
    --quick) quick=1 ;;
    --fix) fix=1 ;;
    --only) only=$2; shift ;;
    --base) base=$2; shift ;;
    -h | --help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

failed=() passed=() skipped=()
step() { # step NAME COMMAND...: run, remember the result
  local name=$1; shift
  echo "── $name"
  if "$@"; then passed+=("$name"); else failed+=("$name"); fi
}

# ── What changed: commits since the merge base, staged, unstaged, untracked.
changed=()
if [ "$mode" = targeted ]; then
  if ! merge_base=$(git merge-base "$base" HEAD 2>/dev/null); then
    echo "No merge base with $base: run with --full, or fetch it first." >&2
    exit 2
  fi
  mapfile -t changed < <(
    {
      git diff --name-only "$merge_base"
      git ls-files --others --exclude-standard
    } | sort -u | while read -r f; do [ -e "$f" ] && echo "$f"; done
  )
  if [ ${#changed[@]} -eq 0 ]; then
    echo "Nothing changed against $base."
    exit 0
  fi
fi
touches() { # touches REGEX: does a changed file match?
  [ "$mode" = full ] && return 0
  printf '%s\n' "${changed[@]}" | grep -Eq "$1"
}

# ── Backend
backend() {
  local bin=backend/.venv/bin py black isort
  if [ -x "$bin/python" ]; then
    py=$root/$bin/python black=$root/$bin/black isort=$root/$bin/isort
  else
    py=$(command -v python3) black=$(command -v black) isort=$(command -v isort)
  fi
  if [ -z "$black" ] || [ -z "$isort" ]; then
    echo "black or isort missing: cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt" >&2
    failed+=("backend tools")
    return
  fi
  cd backend || return

  # Formatting: black then isort, default settings, as the CI.
  local files=()
  if [ "$mode" = targeted ]; then
    mapfile -t files < <(printf '%s\n' "${changed[@]}" | sed -n 's|^backend/\(.*\.py\)$|\1|p')
  else
    mapfile -t files < <(git ls-files --cached --others --exclude-standard -- '*.py')
  fi
  if [ ${#files[@]} -gt 0 ]; then
    if [ "$fix" = 1 ]; then
      step "black + isort (fix)" format "${files[@]}"
    else
      step "black + isort" format_check "${files[@]}"
    fi
  fi

  # Tests: the whole suite with --full, else the test files the change
  # names or touches (same topic in the file name, or an import of the module).
  local tests=()
  if [ "$mode" = full ]; then
    tests=(-n auto)
  else
    local f pkg name stem
    for f in "${changed[@]}"; do
      case "$f" in
        backend/tests/test_*.py) tests+=("${f#backend/}") ;;
        backend/alembic/*) tests+=(tests/test_migrations.py tests/test_models.py) ;;
        .claude/hooks/*) tests+=(tests/test_claude_hooks.py) ;;
        backend/app/*.py | backend/bot/*.py | backend/scripts/*.py)
          name=$(basename "$f" .py)
          [ "$name" = __init__ ] && continue
          pkg=$(dirname "${f#backend/}" | tr / .)
          stem=${name%s}
          tests+=($(ls tests/test_*"$stem"*.py 2>/dev/null))
          tests+=($(grep -lE "$pkg\.$name\b|from $pkg import ([a-z_, ]*, )?$name\b" tests/test_*.py))
          ;;
      esac
    done
    mapfile -t tests < <(printf '%s\n' "${tests[@]}" | sort -u | sed '/^$/d')
  fi
  if [ "$mode" = targeted ] && [ ${#tests[@]} -eq 0 ]; then
    if touches '^backend/'; then
      echo "── pytest: no related test file found (the CI runs the whole suite)."
    fi
  elif ! db_ready "$py"; then
    echo "── pytest: PostgreSQL unreachable (docker compose up -d db), tests skipped."
    # In the CI (CI=true), a missing database is a failure, never a skip.
    if [ -n "${CI:-}" ]; then failed+=("pytest (no database)"); else skipped+=("pytest"); fi
  else
    local ini=${AIDE_DATABASE_INI:-}
    if [ -z "$ini" ] && [ ! -f app/config/database.ini ]; then
      ini=$(mktemp)
      printf '[postgresql]\nhost=localhost\nport=5433\ndatabase=aide\nuser=aide\npassword=aide\n' >"$ini"
    fi
    step "pytest ${tests[*]}" env \
      ${ini:+AIDE_DATABASE_INI=$ini} \
      SECRET_KEY="${SECRET_KEY:-$("$py" -c 'import secrets; print(secrets.token_urlsafe(48))')}" \
      "$py" -m pytest -q -p no:warnings "${tests[@]}"
  fi
  cd "$root" || exit 1
}

# black then isort: isort's default import wrapping differs from black's and
# is the one kept, so `black --check` alone would report false failures.
format() {
  "$black" -q "$@" && "$isort" -q "$@"
}

# The same, on the files as they are, then put them back: lists the files
# the formatters would change, and changes nothing.
format_check() {
  local saved status
  saved=$(mktemp -d)
  tar cf "$saved/files.tar" "$@" && md5sum "$@" >"$saved/before" || return
  format "$@"
  md5sum --quiet -c "$saved/before" 2>/dev/null | sed 's/: FAILED$/ would be reformatted/'
  status=${PIPESTATUS[0]}
  tar xf "$saved/files.tar"
  rm -r "$saved"
  [ "$status" = 0 ] || echo "Run scripts/dev/check.sh --fix (black then isort)."
  return "$status"
}

db_ready() { # can the tests reach their PostgreSQL?
  "$1" - <<'PY' 2>/dev/null
import os, socket, urllib.parse
url = os.environ.get("AIDE_TEST_DATABASE_URL", "postgresql://localhost:5433/")
u = urllib.parse.urlsplit(url.replace("+psycopg", ""))
socket.create_connection((u.hostname or "localhost", u.port or 5432), timeout=2).close()
PY
}

# ── Frontend
frontend() {
  cd frontend || return
  if [ ! -x node_modules/.bin/tsc ]; then
    echo "frontend/node_modules missing: cd frontend && npm ci" >&2
    failed+=("frontend tools")
    cd "$root"
    return
  fi
  local files=(.)
  if [ "$mode" = targeted ]; then
    mapfile -t files < <(printf '%s\n' "${changed[@]}" | sed -nE 's#^frontend/(.*\.(ts|tsx|js))$#\1#p')
  fi
  if [ "$fix" = 1 ] && [ ${#files[@]} -gt 0 ]; then
    node_modules/.bin/eslint --fix "${files[@]}"
  fi
  step "tsc" node_modules/.bin/tsc --noEmit -p .
  if [ ${#files[@]} -gt 0 ]; then
    step "eslint ${files[*]}" node_modules/.bin/eslint "${files[@]}"
  fi
  if [ "$quick" = 0 ]; then
    step "build" npm run --silent build
  fi
  cd "$root" || exit 1
}

if [ "$only" != frontend ] && touches '^(backend/|\.claude/hooks/)'; then backend; fi
if [ "$only" != backend ] && touches '^frontend/'; then frontend; fi

if [ $((${#passed[@]} + ${#failed[@]} + ${#skipped[@]})) -eq 0 ]; then
  echo "No backend or frontend file changed: nothing to check."
  exit 0
fi
echo
for s in "${passed[@]}"; do echo "✓ $s"; done
for s in "${skipped[@]}"; do echo "- $s (skipped)"; done
for s in "${failed[@]}"; do echo "✗ $s"; done
[ ${#failed[@]} -eq 0 ]
