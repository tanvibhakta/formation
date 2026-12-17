#!/bin/bash
# Refuse foreground polling loops (`until <check>; do sleep N; done`, `while …; sleep`).
# A foreground loop holds the whole session awake, and its context, until the loop ends.
# Claude Code itself refuses only a standalone `sleep N`, so loops slip through.
# Background runs (run_in_background: true) are allowed: the runtime notifies on exit.

INPUT=$(cat)
[ "$(jq -r '.tool_input.run_in_background // false' <<<"$INPUT")" = "true" ] && exit 0
COMMAND=$(jq -r '.tool_input.command // empty' <<<"$INPUT")

# A loop keyword at a command start, a `do`, and a `sleep` inside the loop.
if grep -qE '(^|[;&|({[:space:]])(until|while)[[:space:]]' <<<"$COMMAND" \
  && grep -qE '(^|[;&|[:space:]])do([[:space:]]|$)' <<<"$COMMAND" \
  && grep -qE '(^|[;&|[:space:]])sleep[[:space:]]+[0-9]' <<<"$COMMAND"; then
  cat <<'MSG' >&2
BLOCKED: foreground polling loop (until/while … sleep).

Wait without polling in the foreground:
- For a command you start, run it with run_in_background: true; you are notified when it exits.
- For a GitHub PR, run or check, use `gh event listen` (or `gh run watch`) with run_in_background: true.
MSG
  exit 2
fi
exit 0
