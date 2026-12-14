#!/usr/bin/env bats
# hot-sauce/bin/claude-sessions-status, run against a throwaway $HOME with
# fixture transcripts and a fake `claude` that prints a canned agents list.

bats_require_minimum_version 1.5.0

SCRIPT="$BATS_TEST_DIRNAME/../hot-sauce/bin/claude-sessions-status"

ARCHIVE='{"type":"system","subtype":"informational","content":"Remote Control disconnected — this session was ended or archived from another device or app (code 4090)","timestamp":"%s"}'
REOPEN='{"type":"system","subtype":"bridge_status","content":"/remote-control is active · Continue here","timestamp":"%s"}'
PROMPT='{"type":"user","message":{"role":"user","content":"%s"},"timestamp":"%s"}'

setup() {
    export HOME="$BATS_TEST_TMPDIR/home"
    mkdir -p "$HOME/.claude/projects/p" "$BATS_TEST_TMPDIR/bin"
    printf '#!/bin/sh\ncat "$HOME/agents.json"\n' > "$BATS_TEST_TMPDIR/bin/claude"
    chmod +x "$BATS_TEST_TMPDIR/bin/claude"
    export PATH="$BATS_TEST_TMPDIR/bin:$PATH"
    echo '[]' > "$HOME/agents.json"
}

# transcript <session-id> <line>...
transcript() {
    local id=$1; shift
    printf '%s\n' "$@" > "$HOME/.claude/projects/p/$id.jsonl"
}

@test "resumable: skips a session archived after the last prompt, even if a resume reopened it" {
    transcript aaaa "$(printf "$PROMPT" "hi" 2026-12-01T00:00:00Z)" \
        "$(printf "$ARCHIVE" 2026-12-02T00:00:00Z)" \
        "$(printf "$REOPEN" 2026-12-03T00:00:00Z)" \
        "$(printf "$PROMPT" "<task-notification>x</task-notification>" 2026-12-03T00:00:01Z)"
    run "$SCRIPT" --resumable aaaa
    [ "$status" -eq 0 ]
    [ -z "$(echo "$output" | grep -v '^skip')" ]
    [[ "$output" == *"skip aaaa: archived in the app at 2026-12-02"* ]]
}

@test "resumable: keeps a session the person typed in after archiving, and one never archived" {
    transcript bbbb "$(printf "$ARCHIVE" 2026-12-02T00:00:00Z)" "$(printf "$PROMPT" "back" 2026-12-04T00:00:00Z)"
    transcript cccc "$(printf "$PROMPT" "hi" 2026-12-01T00:00:00Z)"
    run --separate-stderr "$SCRIPT" --resumable bbbb cccc
    [ "$output" = "$(printf 'bbbb\ncccc')" ]
}

@test "resumable: skips an id with no transcript" {
    run --separate-stderr "$SCRIPT" --resumable dddd
    [ -z "$output" ]
    [[ "$stderr" == *"no transcript"* ]]
}

@test "report: a ghost with uncommitted work gets no claude rm line" {
    wt="$BATS_TEST_TMPDIR/wt"
    git init -q "$wt" && echo x > "$wt/f"
    mkdir -p "$HOME/.claude/jobs/eeee"
    echo "{\"worktreePath\":\"$wt\"}" > "$HOME/.claude/jobs/eeee/state.json"
    echo '[{"id":"eeee","kind":"background","state":"blocked","sessionId":"eeee-1","name":"ghost"}]' > "$HOME/agents.json"
    run "$SCRIPT"
    [ "$status" -eq 0 ]
    [[ "$output" == *"1 uncommitted files"* ]]
    [[ "$output" == *"keep: has work that isn't pushed"* ]]
    [[ "$output" != *"claude rm"* ]]
}
