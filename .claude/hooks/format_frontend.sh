#!/usr/bin/env bash
# PostToolUse hook: apply eslint's automatic fixes to a frontend TypeScript or
# JavaScript file after Claude edits it, with the project's own config.
#
# Always silent and exits 0: it never blocks an edit and costs no tokens.
# What eslint cannot fix is left to the end-of-task check and to the CI.
# It does nothing if frontend/node_modules is not installed.

f=$(jq -r '.tool_input.file_path // empty')
case "$f" in
  */node_modules/* | */build/* | */.react-router/*) exit 0 ;;
  */frontend/*.ts | */frontend/*.tsx | */frontend/*.js) ;;
  *) exit 0 ;;
esac
[ -f "$f" ] || exit 0

front="${f%%/frontend/*}/frontend"
eslint="$front/node_modules/.bin/eslint"
[ -x "$eslint" ] || exit 0

cd "$front" || exit 0
"$eslint" --fix "$f" >/dev/null 2>&1
exit 0
