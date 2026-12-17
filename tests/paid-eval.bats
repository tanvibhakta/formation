#!/usr/bin/env bats
# Tests for hot-sauce/bin/paid-eval against a fake into checkout whose `bun` is
# a stub. The stub never sees real keys: `op` is stubbed too, and passes the
# op:// references through, so no paid eval and no 1Password read happens.

PAID_EVAL="$BATS_TEST_DIRNAME/../hot-sauce/bin/paid-eval"

setup() {
    export HOME="$BATS_TEST_TMPDIR/home"
    mkdir -p "$HOME/.config/paid-eval"
    echo '{"CF_REF":"op://test/cf/credential","JEV_REF":"op://test/jev/credential"}' > "$HOME/.config/paid-eval/refs.json"
    export PAID_EVAL_LOG="$BATS_TEST_TMPDIR/log.jsonl"
    mkdir -p "$BATS_TEST_TMPDIR/bin" "$BATS_TEST_TMPDIR/into"
    cat > "$BATS_TEST_TMPDIR/bin/bun" <<'EOF'
#!/bin/bash
echo "stub bun $* cf=$CF_AIG_TOKEN"
echo "spend: runner \$${STUB_COST:-1.25}, judge 10 in / 5 out tokens, guard 0 calls, unmetered 0"
EOF
    printf '#!/bin/bash\n[ "$1" = run ] && [ "$2" = -- ] && shift 2 && exec "$@"\n' > "$BATS_TEST_TMPDIR/bin/op"
    printf '#!/bin/bash\necho fake-token\n' > "$BATS_TEST_TMPDIR/bin/security"
    chmod +x "$BATS_TEST_TMPDIR"/bin/*
    export PATH="$BATS_TEST_TMPDIR/bin:$PATH"
    cd "$BATS_TEST_TMPDIR/into"
    git init -q
    echo '{"name":"into","scripts":{"eval:fake":"x"}}' > package.json
}

@test "paid-eval: refuses without a cost cap, or with a zero one" {
    run "$PAID_EVAL" eval:fake
    [ "$status" -eq 2 ] && [[ "$output" == *"cost cap is required"* ]]
    run "$PAID_EVAL" eval:fake --cap-usd 0
    [ "$status" -eq 2 ]
    [ ! -e "$PAID_EVAL_LOG" ]
}

@test "paid-eval: refuses a name that is not one of into's eval scripts" {
    run "$PAID_EVAL" 'eval;ls' --cap-usd 2
    [ "$status" -eq 2 ] && [[ "$output" == *"not an eval script name"* ]]
    run "$PAID_EVAL" eval:nope --cap-usd 2
    [ "$status" -eq 2 ] && [[ "$output" == *"no 'eval:nope' script"* ]]
}

@test "paid-eval: refuses outside an into checkout" {
    echo '{"name":"other"}' > package.json
    run "$PAID_EVAL" eval:fake --cap-usd 2
    [ "$status" -eq 2 ] && [[ "$output" == *"not an into checkout"* ]]
}

@test "paid-eval: runs with key references, passes eval args, logs cost under cap" {
    run "$PAID_EVAL" eval:fake --cap-usd 2 --pr 12 -- --repeat 3
    [ "$status" -eq 0 ]
    [[ "$output" == *"stub bun run eval:fake --repeat 3 cf=op://test/cf/credential"* ]]
    [[ "$output" == *'runner spend $1.25 of $2 cap'* ]]
    run jq -r '"\(.script) \(.cap_usd) \(.runner_cost_usd) \(.over_cap) \(.pr) \(.exit)"' "$PAID_EVAL_LOG"
    [ "$output" = "eval:fake 2 1.25 false 12 0" ]
}

@test "paid-eval: flags a run over its cap" {
    STUB_COST=3.5 run "$PAID_EVAL" eval:fake --cap-usd 2
    [[ "$output" == *"OVER CAP"* ]]
    [ "$(jq -r .over_cap "$PAID_EVAL_LOG")" = true ]
}
