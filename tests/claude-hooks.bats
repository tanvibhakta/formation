#!/usr/bin/env bats
# Tests for the Claude Code hooks in hot-sauce/claude/hooks, fed the JSON that
# Claude Code sends a PreToolUse hook. Exit 2 means the tool call is refused.

HOOKS="$BATS_TEST_DIRNAME/../hot-sauce/claude/hooks"

poll() {  # poll <command> [run_in_background]
    jq -n --arg c "$1" --argjson bg "${2:-false}" \
        '{tool_name:"Bash", tool_input:{command:$c, run_in_background:$bg}}' \
        | "$HOOKS/block-foreground-poll.sh"
}

@test "poll: refuses foreground until/while … sleep loops" {
    for cmd in \
        'until gh run view 123 --json status -q .status | rg -q completed; do sleep 30; done' \
        'until [ -f out.json ]; do sleep 5; done; cat out.json' \
        'while ! curl -sf localhost:5173 >/dev/null; do sleep 2; done' \
        'while true; do gh pr checks 2595 && break; sleep 60; done' \
        $'until gh pr view 2596 --json state -q .state | rg -q MERGED\ndo\n  sleep 45\ndone' \
        'cd ~/Code/alt.inc/into && until bun run merge:check; do sleep 120; done' \
        'until rg -q "exit=" /private/tmp/claude-501/x/tasks/b71we0pwt.output; do sleep 10; done; rg "passed|failed" run.log | tail -3' \
        "W=~/w; until curl -s https://into.fyi/ | rg -q '\"size\"' ; do sleep 10; done; echo live" \
        'until false; do sleep 20; done'
    do
        run poll "$cmd"
        [ "$status" -eq 2 ] || { echo "not refused: $cmd"; return 1; }
        [[ "$output" == *run_in_background* ]]
    done
}

@test "poll: allows the same loop with run_in_background" {
    run poll 'until gh run view 123 --json status -q .status | rg -q completed; do sleep 30; done' true
    [ "$status" -eq 0 ]
}

@test "poll: allows loops without sleep, and commands that only mention the words" {
    for cmd in \
        'while read -r f; do echo "$f"; done < files.txt' \
        'for i in 1 2 3; do echo $i; done' \
        'rg -n "until|while" src/ && sleep 1' \
        'gh run watch 123 --exit-status' \
        'git commit -m "wait until CI is green; then sleep"'
    do
        run poll "$cmd"
        [ "$status" -eq 0 ] || { echo "refused: $cmd"; return 1; }
    done
}
