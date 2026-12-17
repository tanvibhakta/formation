# Amphetamine: awake indefinitely

Keeps a Mac awake with no end time. Set up on the MacBook Air.

```sh
hot-sauce/services/amphetamine/setup.sh
```

Run it on the Mac itself, after `./slay` has installed Amphetamine from the
App Store (`swag/apps`, id `937984704`). It is idempotent.

## What it does

- **A LaunchAgent, `com.tanvi.amphetamine-indefinite`**, runs at every login.
  It opens Amphetamine and starts a session with
  `start new session with options {duration:0, interval:0, displaySleepAllowed:true}`.
  `duration:0, interval:0` is the infinite session in Amphetamine's AppleScript
  dictionary (`Amphetamine.app/Contents/Resources/Amphetamine.sdef`).
- **Starts the session now**, then checks `session time remaining`, which
  returns `0` only for an infinite session.

Display sleep stays allowed, so the screen still turns off on its own timer
(10 minutes on battery, see `hot-sauce/macos-defaults.sh`). Only system sleep
is held off.

## Why a LaunchAgent and not Amphetamine's own settings

Amphetamine can start a session at launch, but its default duration is stored
as an index into its menu (`Default Duration`), with no documented meaning.
The AppleScript command is documented, so the agent uses it.

## Traps

- **Closing the lid still sleeps the Mac** unless Amphetamine's closed-display
  mode is on, and that needs an external display and power.
- **Amphetamine ends the session at low battery** if "End Session On Low
  Battery" is on (25% by default). Leave it on for a laptop.
- **The first run asks for permission** to let the script control Amphetamine
  (Automation). Allow it, or the check fails.

## Remove

```sh
launchctl bootout gui/$(id -u)/com.tanvi.amphetamine-indefinite
rm ~/Library/LaunchAgents/com.tanvi.amphetamine-indefinite.plist
osascript -e 'tell application "Amphetamine" to end session'
```
