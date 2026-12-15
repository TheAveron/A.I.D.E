#!/usr/bin/env bash
# Stop hook: before Claude ends its turn, run the quick check of what changed
# against origin/main (scripts/dev/check.sh --quick: formatting, related
# tests, tsc, eslint). If it fails, the turn goes on and Claude gets the end
# of the report on stderr (exit 2), so every task ends on a clean state.
#
# - Once only: when Claude is already continuing because of this hook
#   (stop_hook_active), it lets the turn end, to never loop.
# - Silent and quick when nothing changed since the last passing run: the
#   state that passed is remembered in .git/claude-check-ok.
# - Exits 0 when the repository or the script is missing.

input=$(cat)
[ "$(printf '%s' "$input" | jq -r '.stop_hook_active // false')" = true ] && exit 0

root=${CLAUDE_PROJECT_DIR:-.}
cd "$root" 2>/dev/null || exit 0
script=scripts/dev/check.sh
[ -x "$script" ] || exit 0
git_dir=$(git rev-parse --absolute-git-dir 2>/dev/null) || exit 0
base=$(git merge-base origin/main HEAD 2>/dev/null) || exit 0

# Fingerprint of the change: the diff against the merge base and the
# untracked files.
state=$(
  {
    git diff "$base"
    git ls-files --others --exclude-standard -z | xargs -0 -r md5sum 2>/dev/null
  } | md5sum | cut -d' ' -f1
)
stamp="$git_dir/claude-check-ok"
[ -f "$stamp" ] && [ "$(cat "$stamp")" = "$state" ] && exit 0

report=$("$script" --quick 2>&1)
if [ $? -eq 0 ]; then
  echo "$state" >"$stamp"
  exit 0
fi
{
  echo "scripts/dev/check.sh --quick failed on the current changes. Fix them before ending (or say why they cannot be fixed now):"
  printf '%s\n' "$report" | tail -n 60
} >&2
exit 2
