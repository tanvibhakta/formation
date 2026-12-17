#!/usr/bin/env zsh

###############################################################################
# AMPHETAMINE: KEEP THIS MAC AWAKE INDEFINITELY
#
# Installs a LaunchAgent that, at every login, opens Amphetamine and starts an
# indefinite session through its AppleScript API. Display sleep stays allowed,
# so the screen still dims on its own timer; only system sleep is held off.
#
# Not wired into hot-sauce/setup.sh: that installs hot-sauce/launchagents on
# every Mac, and this is per machine (the MacBook Air). Safe to run repeatedly.
###############################################################################

set -e

LABEL="com.tanvi.amphetamine-indefinite"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/$LABEL.log"
APP="/Applications/Amphetamine.app"

# duration:0, interval:0 is Amphetamine's documented "infinite" session
# (see Contents/Resources/Amphetamine.sdef, `start new session`).
SESSION='tell application "Amphetamine" to start new session with options {duration:0, interval:0, displaySleepAllowed:true}'

if [ ! -d "$APP" ]; then
    print "  [✗] $APP not found. It comes from swag/apps (App Store id 937984704):"
    print "      sign in to the App Store, run ./slay, then run this again."
    exit 1
fi

# Retry for up to a minute: right after login, Amphetamine may not answer
# Apple events yet.
mkdir -p "${PLIST:h}" "${LOG:h}"
rendered="<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">
<plist version=\"1.0\">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/zsh</string>
    <string>-c</string>
    <string>open -ga Amphetamine; for i in {1..30}; do /usr/bin/osascript -e '$SESSION' &amp;&amp; exit 0; sleep 2; done; exit 1</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>"

if [ -f "$PLIST" ] && [ "$(cat "$PLIST")" = "$rendered" ] \
    && launchctl print "gui/$(id -u)/$LABEL" &>/dev/null; then
    print "  [✓] $LABEL already installed"
else
    print -r -- "$rendered" > "$PLIST"
    launchctl bootout "gui/$(id -u)/$LABEL" &>/dev/null || true
    launchctl bootstrap "gui/$(id -u)" "$PLIST"
    print "  [✓] Installed $LABEL (runs at every login)"
fi

# Start the session now too, and prove it is indefinite: `session time
# remaining` returns 0 only for an infinite session.
open -ga Amphetamine
for _ in {1..15}; do
    /usr/bin/osascript -e "$SESSION" &>/dev/null && break
    sleep 2
done
remaining="$(/usr/bin/osascript -e 'tell application "Amphetamine" to session time remaining' 2>&1)" || true
if [ "$remaining" = "0" ]; then
    print "  [✓] Amphetamine session running, duration: indefinite"
else
    print "  [✗] No indefinite session (session time remaining: $remaining)."
    print "      If macOS asked whether to let this control Amphetamine, allow it and run this again."
    exit 1
fi
