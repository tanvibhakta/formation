#!/usr/bin/env zsh

###############################################################################
# NOTES SYNC: the ~/Notes vault on every Mac, through the home server
#
# Syncthing keeps ~/Notes the same on each Mac. The home server MacBook is the
# hub: every other Mac shares the folder with it alone, and it is always on, so
# a change reaches the others even while they sleep. The phone reaches the
# same folder over SFTP with Autosync (see README.md).
#
# Run on each Mac. The hub needs nothing else; another Mac needs `ssh` to the
# hub with a key (README.md, "Adding a Mac"). Safe to run repeatedly.
###############################################################################

set -e

HUB_NAME="Tanvis-MacBook-Pro"            # the home server's LocalHostName
HUB_HOST="$HUB_NAME.local"
HUB_TAILSCALE="100.74.173.13"            # its Tailscale address (services/pihole)
FOLDER_ID="notes"
VAULT="$HOME/Notes"
ST_VERSION="v2.2.0"                      # Intel only; Homebrew Macs take brew's
KASTELO_TEAM="LQE5SYM783"                # Syncthing's Developer ID team

ok()   { print "  [✓] $1"; }
warn() { print "  [!] $1"; }
fail() { print "  [✗] $1"; exit 1; }

here="${0:A:h}"
. "$here/../laptop-ssh/host-alias.sh"

if [ "$(scutil --get LocalHostName)" = "$HUB_NAME" ]; then
    role=hub; name=home-server
else
    role=member; name="$(laptop_host_alias)"
fi
ok "This Mac: $name ($role)"

###############################################################################
# INSTALL AND START SYNCTHING
###############################################################################
# Homebrew dropped Intel Macs (formation#33), so an Intel Mac runs Syncthing's
# own signed release from ~/.local/opt, which upgrades itself.
if [ "$(uname -m)" = "arm64" ]; then
    export PATH="/opt/homebrew/bin:$PATH"
    brew list syncthing &>/dev/null || brew install syncthing
    brew services list | grep -q '^syncthing *started' || brew services start syncthing
    ST="$(command -v syncthing)"
else
    ST="$HOME/.local/opt/syncthing/syncthing"
    if [ ! -x "$ST" ]; then
        tmp="$(mktemp -d)"; zip="syncthing-macos-amd64-$ST_VERSION.zip"
        base="https://github.com/syncthing/syncthing/releases/download/$ST_VERSION"
        curl -fsSL -o "$tmp/$zip" "$base/$zip"
        curl -fsSL -o "$tmp/sums" "$base/sha256sum.txt.asc"
        want="$(grep " $zip\$" "$tmp/sums" | cut -d' ' -f1)"
        [ -n "$want" ] && [ "$want" = "$(shasum -a 256 "$tmp/$zip" | cut -d' ' -f1)" ] \
            || fail "Checksum mismatch for $zip"
        ditto -x -k "$tmp/$zip" "$tmp/x"
        bin="$(ls "$tmp"/x/*/syncthing)"
        codesign -dv "$bin" 2>&1 | grep -q "TeamIdentifier=$KASTELO_TEAM" \
            || fail "$zip is not signed by Syncthing's team ($KASTELO_TEAM)"
        mkdir -p "${ST:h}" "$HOME/.local/bin"
        cp "$bin" "$ST"; ln -sf "$ST" "$HOME/.local/bin/syncthing"; rm -rf "$tmp"
        ok "Installed Syncthing $ST_VERSION (checksum and signature checked)"
    fi
    plist="$HOME/Library/LaunchAgents/com.tanvi.syncthing.plist"
    if ! launchctl print "gui/$(id -u)/com.tanvi.syncthing" &>/dev/null; then
        mkdir -p "${plist:h}" "$HOME/Library/Logs"
        cat > "$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.tanvi.syncthing</string>
  <key>ProgramArguments</key>
  <array><string>$ST</string><string>serve</string><string>--no-browser</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/syncthing.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/syncthing.log</string>
</dict>
</plist>
EOF
        launchctl bootstrap "gui/$(id -u)" "$plist"
    fi
fi
for _ in {1..30}; do "$ST" cli show system &>/dev/null && break; sleep 2; done
"$ST" cli show system &>/dev/null || fail "Syncthing did not start"
me="$("$ST" device-id)"
ok "Syncthing running ($me)"

###############################################################################
# THE FOLDER
###############################################################################
# .stignore is not synced, so every Mac writes its own. Obsidian's workspace
# files hold per-device window state and would conflict on every switch.
mkdir -p "$VAULT"
stignore='// Managed by formation hot-sauce/services/notes-sync
(?d).DS_Store
(?d)**/.DS_Store
**/.obsidian/workspace.json
**/.obsidian/workspace-mobile.json'
[ "$(cat "$VAULT/.stignore" 2>/dev/null)" = "$stignore" ] || print -r -- "$stignore" > "$VAULT/.stignore"
"$ST" cli config folders list | grep -qx "$FOLDER_ID" \
    || "$ST" cli config folders add --id "$FOLDER_ID" --label Notes --path "$VAULT"
# Rescan every minute, not hourly. The file watcher missed every change on the
# Big MacBook Pro (16 Dec 2026, cause unknown); a ~600-file rescan is cheap, so
# a missed change waits at most a minute.
[ "$("$ST" cli config folders "$FOLDER_ID" rescan-intervals get)" = 60 ] \
    || "$ST" cli config folders "$FOLDER_ID" rescan-intervals set 60
ok "Folder $FOLDER_ID at ~/Notes (rescanned every 60s)"

[ "$role" = hub ] && { ok "Hub ready. Run this on each other Mac to join it."; exit 0; }

###############################################################################
# JOIN THE HUB
###############################################################################
key="$("$ST" cli config gui apikey get)"; addr="$("$ST" cli config gui raw-address get)"
api() { curl -fsS -H "X-API-Key: $key" "http://$addr/rest/$1"; }
connected() {
    api system/connections | python3 -c 'import json,sys
c=json.load(sys.stdin)["connections"].get(sys.argv[1],{})
sys.exit(0 if c.get("connected") else 1)' "$hub"
}

# Already joined: the hub is configured here and connected, so it has accepted
# this Mac. Nothing to change, and no ssh needed.
hub="$(api config/devices | python3 -c 'import json,sys
print(next((d["deviceID"] for d in json.load(sys.stdin) if d["name"]=="home-server"),""))')"
if [ -n "$hub" ] && connected; then
    ok "Already paired with the hub"
else
    # First join: tell the hub about this Mac, over ssh.
    hub_st='$HOME/.local/bin/syncthing'
    hub="$(ssh -o BatchMode=yes -o ConnectTimeout=8 -o StrictHostKeyChecking=accept-new \
        "$HUB_HOST" "$hub_st device-id")" \
        || fail "Can't reach the hub over ssh ($HUB_HOST). See README.md, Adding a Mac."
    ssh -o BatchMode=yes "$HUB_HOST" "S=$hub_st
        \$S cli config devices list | grep -qx $me || \$S cli config devices add --device-id $me --name $name
        \$S cli config folders $FOLDER_ID devices list | grep -qx $me || \$S cli config folders $FOLDER_ID devices add --device-id $me"
    "$ST" cli config devices list | grep -qx "$hub" \
        || "$ST" cli config devices add --device-id "$hub" --name home-server \
            --addresses "tcp://$HUB_TAILSCALE:22000" --addresses dynamic
    "$ST" cli config folders "$FOLDER_ID" devices list | grep -qx "$hub" \
        || "$ST" cli config folders "$FOLDER_ID" devices add --device-id "$hub"
    ok "Paired with the hub"
fi

###############################################################################
# VERIFY
###############################################################################
for _ in {1..30}; do connected && break; sleep 2; done
connected || fail "Not connected to the hub after a minute. Is the hub awake and on Tailscale?"
folder_status="$(api "db/status?folder=$FOLDER_ID")"
ok "Connected to the hub; ~/Notes: $(print -r -- "$folder_status" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(f"{d["state"]}, {d["localFiles"]} of {d["globalFiles"]} files")')"
