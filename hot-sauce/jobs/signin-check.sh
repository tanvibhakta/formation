#!/bin/bash

###############################################################################
# Lists every sign-in the into factory needs that is missing or expired, so
# they can all be done in one sitting. Run on weekday mornings by
# launchagents/com.tanvi.signin-check.plist; safe to run by hand.
#
# Each check is the tool's own status command: none signs in, opens a browser
# or asks for Touch ID. If anything is missing, one Telegram message lists it
# all; if everything is signed in, it stays quiet. Exits 1 when something is
# missing.
#
# Skipped on machines without a factory (no factory.local.json).
#
#   --dry-run   print the message instead of sending it
###############################################################################

set -uo pipefail

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"

INTO="${SIGNIN_INTO:-$HOME/Code/alt.inc/into}"
FACTORY="${SIGNIN_FACTORY:-$HOME/Code/alt.inc/into-software-factory}"
HERMES="${SIGNIN_HERMES:-$HOME/.hermes/hermes-agent/venv/bin/hermes}"
OP_KEYCHAIN_ITEM="op-service-account-mini"
DRY=false
[ "${1:-}" = "--dry-run" ] && DRY=true

[ -f "$FACTORY/factory.local.json" ] || exit 0

missing=()
echo "── $(date '+%Y-%m-%d %H:%M:%S %z')"

# Admin MCP for Dev, staging and prod. Signing these in includes Google consent.
# They are configured for the into project only, so list them from there.
mcp="$(cd "$INTO" && claude mcp list 2>&1)"
for server in into-v2:Dev into-v2-staging:staging into-v2-prod:prod; do
    name="${server%%:*}"
    line="$(printf '%s\n' "$mcp" | awk -v n="$name:" '$1 == n')"
    case "$line" in
        *Connected*) echo "ok: admin MCP ${server#*:}" ;;
        "") missing+=("admin MCP ${server#*:} ($name): not configured") ;;
        *) missing+=("admin MCP ${server#*:} ($name): ${line##* - }") ;;
    esac
done

# 1Password, as builders use it: the service account token in the Keychain.
token="$(security find-generic-password -s "$OP_KEYCHAIN_ITEM" -w 2>/dev/null)"
if [ -z "$token" ]; then
    missing+=("1Password: no service account token in the Keychain ($OP_KEYCHAIN_ITEM)")
elif ! OP_SERVICE_ACCOUNT_TOKEN="$token" op user get --me >/dev/null 2>&1; then
    missing+=("1Password: service account token rejected (expired or revoked)")
else
    echo "ok: 1Password service account"
fi
unset token

if codex login status >/dev/null 2>&1; then echo "ok: Codex"
else missing+=("Codex: not logged in (codex login)"); fi

if gh auth status >/dev/null 2>&1; then echo "ok: GitHub"
else missing+=("GitHub: gh not signed in (gh auth login)"); fi

[ "${#missing[@]}" -eq 0 ] && { echo "all signed in"; exit 0; }

body="$(printf 'Sign in to these on the mini:\n'; printf -- '- %s\n' "${missing[@]}")"
echo "$body"
if $DRY; then
    echo "(dry run: not sent)"
else
    "$HERMES" send --to telegram --subject "[mini sign-in check]" "$body" \
        || echo "signin-check: Telegram send failed" >&2
fi
exit 1
