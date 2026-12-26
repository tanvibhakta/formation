#!/usr/bin/env bash

###############################################################################
# macOS Defaults
# Applies system-level preferences using `defaults write`.
# Generated from Tanvi's machine — edit intentionally.
###############################################################################

set -e

if type print_success &>/dev/null; then
    HAS_HELPERS=true
else
    print_success() { printf "  [✓] $1\n"; }
    print_success_muted() { printf "  [✓] $1 (skipped)\n"; }
fi

echo ""
echo "  ── Trackpad ──"
# Each setting goes to two domains: AppleMultitouchTrackpad is a built-in
# trackpad, AppleBluetoothMultitouch.trackpad a Magic Trackpad. System Settings
# writes both; writing only the Bluetooth one left tap to click off on a
# laptop's own trackpad. Takes effect after logging out and back in.
for TP in com.apple.AppleMultitouchTrackpad com.apple.driver.AppleBluetoothMultitouch.trackpad; do
    # Tap to click
    defaults write $TP Clicking -bool true
    # Right-click (two-finger tap)
    defaults write $TP TrackpadRightClick -bool true
    # Smart zoom (two-finger double tap)
    defaults write $TP TrackpadTwoFingerDoubleTapGesture -int 1
    # No Look Up on a three-finger tap
    defaults write $TP TrackpadThreeFingerTapGesture -int 0
done
# Tap to click, as the login screen and the current user's session read it.
defaults write NSGlobalDomain com.apple.mouse.tapBehavior -int 1
defaults -currentHost write NSGlobalDomain com.apple.mouse.tapBehavior -int 1
defaults -currentHost write NSGlobalDomain com.apple.trackpad.threeFingerTapGesture -int 0
# Force Click and haptic feedback off
defaults write NSGlobalDomain com.apple.trackpad.forceClick -bool false
# Tracking speed (0=slow, 3=fast)
defaults write NSGlobalDomain com.apple.trackpad.scaling -float 1
print_success "Trackpad preferences set"

echo ""
echo "  ── Dock ──"
# Position on screen
defaults write com.apple.dock orientation -string "right"
# Icon size
defaults write com.apple.dock tilesize -int 35
# Magnification
defaults write com.apple.dock magnification -bool true
defaults write com.apple.dock largesize -int 128
# Auto-hide
defaults write com.apple.dock autohide -bool true
# Minimize effect
defaults write com.apple.dock mineffect -string "scale"
# No launch animation bounce
defaults write com.apple.dock launchanim -bool false
# Don't show recent apps
defaults write com.apple.dock show-recents -bool false
# Don't auto-rearrange spaces based on recent use
defaults write com.apple.dock mru-spaces -bool false
# Group apps in Exposé
defaults write com.apple.dock expose-group-apps -bool true
# No pinned apps; Alfred launches them. Running apps still appear.
defaults write com.apple.dock persistent-apps -array
print_success "Dock preferences set"

echo ""
echo "  ── Windows & Spaces ──"
# No macOS window tiling (edge drag, top-edge drag, Option-drag); Rectangle tiles.
defaults write com.apple.WindowManager EnableTilingByEdgeDrag -bool false
defaults write com.apple.WindowManager EnableTopTilingByEdgeDrag -bool false
defaults write com.apple.WindowManager EnableTilingOptionAccelerator -bool false
# Switching to an app doesn't jump to a Space with its windows
defaults write NSGlobalDomain AppleSpacesSwitchOnActivate -bool false
# Clicking in a scroll bar jumps to the spot clicked
defaults write NSGlobalDomain AppleScrollerPagingBehavior -bool true
print_success "Window and Space preferences set"

echo ""
echo "  ── Menu Bar ──"
# Hide the Spotlight icon (Alfred replaces it)
defaults -currentHost write com.apple.Spotlight MenuItemHidden -bool true
# Always show Bluetooth; never show Sound or Now Playing. The -currentHost
# values (18 = always, 8 = never) are what System Settings reads back.
defaults write com.apple.controlcenter "NSStatusItem Visible Bluetooth" -bool true
defaults write com.apple.controlcenter "NSStatusItem Visible Sound" -bool false
defaults write com.apple.controlcenter "NSStatusItem Visible NowPlaying" -bool false
defaults -currentHost write com.apple.controlcenter Bluetooth -int 18
defaults -currentHost write com.apple.controlcenter Sound -int 8
defaults -currentHost write com.apple.controlcenter NowPlaying -int 8
print_success "Menu bar items set"

echo ""
echo "  ── Hot Corners ──"
# Possible values:
#  0: no-op  2: Mission Control  3: App Windows  4: Desktop
#  5: Screen Saver  10: Sleep Display  11: Launchpad
#  12: Notification Center  13: Lock Screen  14: Quick Note
# Top-left → Start Screen Saver
defaults write com.apple.dock wvous-tl-corner -int 5
defaults write com.apple.dock wvous-tl-modifier -int 0
# Top-right → Lock Screen
defaults write com.apple.dock wvous-tr-corner -int 13
defaults write com.apple.dock wvous-tr-modifier -int 0
# Bottom-right → disabled
defaults write com.apple.dock wvous-br-corner -int 1
defaults write com.apple.dock wvous-br-modifier -int 0
print_success "Hot corners set"

echo ""
echo "  ── Finder ──"
# Show path bar at bottom
defaults write com.apple.finder ShowPathbar -bool true
# No default view style (FXPreferredViewStyle): it changes with the task at
# hand, and setting it here would reset the choice on every slay run.
# Empty items out of the Trash after 30 days
defaults write com.apple.finder FXRemoveOldTrashItems -bool true
print_success "Finder preferences set"

echo ""
echo "  ── Keyboard ──"
# Fast key repeat (lower = faster; macOS default is 6)
defaults write NSGlobalDomain KeyRepeat -int 2
# Short delay before repeat starts (lower = shorter; macOS default is 25)
defaults write NSGlobalDomain InitialKeyRepeat -int 15
# Tab moves between every control in a dialog, not just text fields
defaults write NSGlobalDomain AppleKeyboardUIMode -int 3
# Turn off system shortcuts. IDs: 64 = Spotlight (⌘Space) and 65 = Finder
# search (⌥⌘Space), both freed for Alfred; 52 = Dock hiding (⌥⌘D).
# The parameters are the shortcut's own keys, kept so re-enabling restores it.
disable_hotkey() {
    defaults write com.apple.symbolichotkeys AppleSymbolicHotKeys -dict-add "$1" \
        "<dict><key>enabled</key><false/><key>value</key><dict><key>parameters</key><array><integer>$2</integer><integer>$3</integer><integer>$4</integer></array><key>type</key><string>standard</string></dict></dict>"
}
disable_hotkey 64 32 49 1048576
disable_hotkey 65 32 49 1572864
disable_hotkey 52 100 2 1572864
# Caps Lock → Control: see launchagents/com.tanvi.capslock-control.plist, which
# setup.sh loads. Applied here too so it works before the next login.
hidutil property --set '{"UserKeyMapping":[{"HIDKeyboardModifierMappingSrc":0x700000039,"HIDKeyboardModifierMappingDst":0x7000000E0}]}' >/dev/null
print_success "Keyboard preferences set"

echo ""
echo "  ── Language, Sound & Screenshots ──"
# English (US) as the language, India as the region (dates, units, currency).
# Takes effect after logging out and back in.
defaults write NSGlobalDomain AppleLanguages -array "en-US" "en-IN"
defaults write NSGlobalDomain AppleLocale -string "en_US@rg=inzzzz"
# Alert sound
defaults write NSGlobalDomain com.apple.sound.beep.sound -string "/System/Library/Sounds/Tink.aiff"
# Show mouse clicks in screen recordings
defaults write com.apple.screencapture showsClicks -bool true
print_success "Language, sound and screenshot preferences set"

echo ""
echo "  ── Screen Saver, Lock Screen & Display Sleep ──"
# Disable idle screensaver entirely.
# -currentHost is required: screensaver settings live in the per-host ByHost plist.
defaults -currentHost write com.apple.screensaver idleTime -int 0
# Engage the lock-screen auth prompt on explicit locks (Ctrl+Cmd+Q, lid close,
# hot corner). Despite the name, askForPassword=1 is what enables Touch ID on
# the lock screen on FileVault-protected Macs — the prompt offers Touch ID first
# with password as fallback. With idleTime=0 above, this never fires from idle.
defaults -currentHost write com.apple.screensaver askForPassword -int 1
defaults -currentHost write com.apple.screensaver askForPasswordDelay -int 0
# Display never sleeps from idle on the charger (-c), but sleeps after 10 minutes
# on battery (-b): a laptop that never dims its screen drains in a few hours.
# Desktops (the Mac mini) have no battery profile, so -b is only set where one exists.
sudo pmset -c displaysleep 0
if pmset -g batt | grep -q InternalBattery; then
    sudo pmset -b displaysleep 10
fi
print_success "Screen saver, lock screen, and display sleep configured"

echo ""
echo "  ── Software Updates ──"
# macOS updates happen only when run by hand. Background downloads stage
# multi-GB updates on a disk that is often nearly full, and the 15.8.2
# update preceded a week of Spotlight trouble.
SU=/Library/Preferences/com.apple.SoftwareUpdate
sudo defaults write $SU AutomaticCheckEnabled -bool false
sudo defaults write $SU AutomaticDownload -bool false
sudo defaults write $SU AutomaticallyInstallMacOSUpdates -bool false
sudo defaults write $SU CriticalUpdateInstall -bool false
sudo defaults write $SU ConfigDataInstall -bool false
# App Store app updates.
sudo defaults write /Library/Preferences/com.apple.commerce AutoUpdate -bool false
print_success "Automatic updates off"

echo ""
echo "  ── Apply changes ──"
# Restart affected apps to pick up changes
killall Dock 2>/dev/null || true
killall Finder 2>/dev/null || true
killall ControlCenter SystemUIServer 2>/dev/null || true
# Reload keyboard shortcuts without logging out. Found through PATH (its folder
# appended) so the test suite's stub replaces it, as it does hidutil above.
PATH="$PATH:/System/Library/PrivateFrameworks/SystemAdministration.framework/Resources" \
    activateSettings -u 2>/dev/null || true
print_success "Dock, Finder and menu bar restarted"
