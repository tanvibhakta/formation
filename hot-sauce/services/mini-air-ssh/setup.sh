#!/usr/bin/env bash

###############################################################################
# LET THE MAC MINI AND THE MACBOOK AIR SSH INTO EACH OTHER
#
# Run from any Mac that can already SSH into both (e.g. the laptop). Puts each
# machine's ~/.ssh/id_rsa.pub in the other's authorized_keys, unrestricted,
# then proves both directions with a real login.
#
# Safe to run repeatedly. Every step checks before it acts.
###############################################################################

set -euo pipefail

MINI="${1:-into-tanvibhakta.local}"
AIR="${2:-Tanvis-MacBook-Air.local}"
SSH=(ssh -o BatchMode=yes -o ConnectTimeout=8)

if ! type print_success &>/dev/null; then
    print_success() { printf "  [✓] %s\n" "$1"; }
    print_error() { printf "  [✗] %s\n" "$1"; }
fi

# authorize FROM TO: put FROM's public key in TO's authorized_keys.
authorize() {
    local from="$1" to="$2" pubkey body
    pubkey="$("${SSH[@]}" "$from" '[ -f ~/.ssh/id_rsa ] || ssh-keygen -q -t rsa -b 4096 -N "" -f ~/.ssh/id_rsa; cat ~/.ssh/id_rsa.pub')"
    body="$(awk '{print $2}' <<<"$pubkey")"
    # Drop any older line for the same key (e.g. a temporary from=/expiry-time
    # entry from a cable-only copy) so the unrestricted one is the only match.
    "${SSH[@]}" "$to" "mkdir -p ~/.ssh && chmod 700 ~/.ssh && touch ~/.ssh/authorized_keys &&
        if grep -qxF '$pubkey' ~/.ssh/authorized_keys; then echo present; else
        grep -vF '$body' ~/.ssh/authorized_keys > ~/.ssh/ak.new || true
        echo '$pubkey' >> ~/.ssh/ak.new && chmod 600 ~/.ssh/ak.new && mv ~/.ssh/ak.new ~/.ssh/authorized_keys
        echo added; fi" >/dev/null
    # A real login, with the target's host key accepted on first use.
    if [ "$("${SSH[@]}" "$from" "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=8 $to echo ok")" = "ok" ]; then
        print_success "$from can SSH into $to"
    else
        print_error "$from still can't SSH into $to"
        exit 1
    fi
}

authorize "$MINI" "$AIR"
authorize "$AIR" "$MINI"
