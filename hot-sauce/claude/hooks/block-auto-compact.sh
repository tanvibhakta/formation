#!/bin/bash
# Refuse automatic compaction; a manual /compact still runs. Compaction should happen
# at a natural point, from a handoff the person has read, not when a token threshold
# fires mid-thought.
# https://blog.jonudell.net/2026/12/01/say-no-to-autocompaction-yes-to-intentional-compaction/

TRIGGER=$(jq -r '.trigger // empty')
if [ "$TRIGGER" = "auto" ]; then
  cat <<'MSG' >&2
Auto-compaction is off. At the next natural point (a task finished, before filing an
issue or starting a new piece of work, or when the topic changes), write a handoff for
the person and ask them to run /compact with a focus, or to start a new session from it.
MSG
  exit 2
fi
exit 0
