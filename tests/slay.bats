#!/usr/bin/env bats
# Characterization tests for ./slay (preflight checks and install loops).
# These pin what the script does today. Tests marked "BUG (pinned)" record a
# known bug; fixing it fails that test, so flip it on purpose.

load test_helper

setup_file() { formation_setup_file; }

@test "1. run outside the repo: twirl not found, exit 1, nothing called" {
    cd "$HOME"
    run_clean "$FORMATION/slay"
    [ "$status" -eq 1 ]
    output_has "./twirl not found"
    [ ! -s "$STUB_LOG" ]
}

@test "2. repo elsewhere and ~/Code/formation absent: moves itself there and relaunches" {
    mkdir -p "$HOME/elsewhere"
    mv "$FORMATION" "$HOME/elsewhere/formation"
    cd "$HOME/elsewhere/formation"
    run_clean ./slay
    [ "$status" -eq 0 ]
    output_has "Moving formation to ~/Code/formation"
    output_has "Re-launching from new location"
    [ -x "$FORMATION/slay" ]
    [ ! -e "$HOME/elsewhere/formation" ]
}

@test "3. internet check: offline stops the run with exit 1; online passes" {
    run_slay FAKE_OFFLINE=1
    [ "$status" -eq 1 ]
    output_has "Please check your internet connection"
    called "ping -q -c1 -t2 google.com"
    none_called "brew"

    reset_log
    run_slay
    [ "$status" -eq 0 ]
    output_has "[✓] Internet connection"
}

@test "4. provisioned machine: Xcode, nvm, Homebrew skipped; Bash-it never installed" {
    run_slay
    [ "$status" -eq 0 ]
    output_has "Xcode already installed. Skipping."
    output_has "NVM already installed. Skipping."
    output_has "Homebrew already installed. Skipping."
    output_lacks "Bash-it"
    not_called "xcode-select --install"
    none_called "git clone --depth=1 https://github.com/Bash-it/bash-it.git"
    none_called "curl -o- https://raw.githubusercontent.com/nvm-sh/nvm"
}

@test "5. fresh machine: Xcode and nvm installers run" {
    rm -rf "$HOME/.nvm"
    run_slay FAKE_XCODE_MISSING=1
    [ "$status" -eq 0 ]
    called "xcode-select --install"
    none_called "git clone --depth=1 https://github.com/Bash-it/bash-it.git"
    called "curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/master/install.sh"
    called "nvm install --lts"
    output_has "Using Node v22.0.0"
}

@test "6. brews: installed skipped, missing installed, one failure doesn't stop the rest" {
    swag_as_installed brews | grep -vx -e tmux -e wget > "$FAKE/brew-formulae"
    run_slay FAKE_BREW_FAIL=tmux
    [ "$status" -eq 0 ]
    output_has "git already installed. Skipped."
    not_called "brew install git"
    called "brew install tmux"
    output_has "tmux failed to install. Skipping."
    called "brew install wget"
}

@test "7. casks: installed skipped, missing installed to /Applications, failure skipped" {
    swag_as_installed casks | grep -vx -e vlc -e zoom > "$FAKE/brew-casks"
    run_slay FAKE_BREW_FAIL=vlc
    [ "$status" -eq 0 ]
    output_has "ghostty already installed. Skipped."
    not_called "brew install --cask ghostty --appdir=/Applications"
    called "brew install --cask vlc --appdir=/Applications"
    output_has "vlc failed to install. Skipping."
    called "brew install --cask zoom --appdir=/Applications"
}

@test "7b. tapped cask user/tap/name: tap added once, that cask trusted, skipped once installed" {
    grep -vx barglider "$FAKE/brew-casks" > "$FAKE/casks-tmp" && mv "$FAKE/casks-tmp" "$FAKE/brew-casks"
    run_slay
    [ "$status" -eq 0 ]
    called "brew tap fuzzyideas/tap"
    called "brew trust --cask fuzzyideas/tap/barglider"
    called "brew install --cask fuzzyideas/tap/barglider --appdir=/Applications"

    reset_log
    run_slay
    output_has "fuzzyideas/tap/barglider already installed. Skipped."
    none_called "brew tap fuzzyideas"
    none_called "brew trust"
    none_called "brew install --cask"
}

@test "8. App Store id::Name: missing installed by id, installed skipped by name, spaces kept" {
    grep -v -e '^803453959 ' -e '^775737590 ' "$FAKE/mas-installed" > "$FAKE/mas-tmp" && mv "$FAKE/mas-tmp" "$FAKE/mas-installed"
    run_slay
    [ "$status" -eq 0 ]
    called "mas install 803453959"
    called "mas install 775737590"
    output_has "Installing iA Writer"
    not_called "mas install Writer"
    output_has "Keynote already installed. Skipped."
    not_called "mas install 361285480"
}

@test "9. App Store signed out: each failed install named, one sign-in hint, never 'installed!'" {
    # mas 7 has no `mas account`, so there is no sign-in check up front:
    # installs are tried, and a failure is reported as one.
    grep -v -e '^803453959 ' -e '^775737590 ' "$FAKE/mas-installed" > "$FAKE/mas-tmp" && mv "$FAKE/mas-tmp" "$FAKE/mas-installed"
    run_slay FAKE_MAS_SIGNED_OUT=1
    [ "$status" -eq 0 ]
    not_called "mas account"
    called "mas install 803453959"
    output_has "Slack failed to install"
    output_has "iA Writer failed to install"
    [ "$(grep -c 'signed in to the App Store' <<< "$output")" -eq 1 ]
    output_lacks "Please signin"
    output_has "Keynote already installed. Skipped."
}

@test "10. mas missing from PATH: asks to install mas-cli; a file named mas in the repo doesn't matter" {
    without_stubs mas
    run_slay
    [ "$status" -eq 0 ]
    output_has "Please install mas-cli first: brew install mas. Skipping."
    output_lacks "signed in to the App Store"

    STUBS="$BATS_TEST_DIRNAME/stubs"
    printf '#!/bin/sh\n' > "$FORMATION/mas" && chmod +x "$FORMATION/mas"
    reset_log
    run_slay
    [ "$status" -eq 0 ]
    output_lacks "Please install mas-cli first"
    called "mas list"
}

@test "11. pnpm pkg::binary: binary on PATH skipped, missing added; setup only without PNPM_HOME in ~/.zshrc" {
    rm "$HOME/Library/pnpm/netlify"
    run_slay
    [ "$status" -eq 0 ]
    called "pnpm setup"
    called "pnpm add -g netlify-cli --silent"
    output_has "imageoptim-cli already installed. Skipped."
    none_called "pnpm add -g imageoptim-cli"

    rm -f "$HOME/.zshrc"
    echo 'export PNPM_HOME="$HOME/Library/pnpm"' > "$HOME/.zshrc"
    reset_log
    run_slay
    [ "$status" -eq 0 ]
    not_called "pnpm setup"
    output_has "pnpm already configured in ~/.zshrc"
}

@test "12. brew update and cleanup run once; legacy brew-cask uninstalled" {
    echo brew-cask >> "$FAKE/brew-formulae"
    run_slay
    [ "$status" -eq 0 ]
    [ "$(call_count 'brew update')" -eq 1 ]
    [ "$(call_count 'brew cleanup')" -eq 1 ]
    called "brew uninstall --force brew-cask"
}

@test "13. declining hot sauce: no setup.sh steps, still finishes" {
    # Answers: SSH "enter it in GitHub?" → default (no); hot sauce → n.
    ANSWERS=$'\nn'
    run_slay
    [ "$status" -eq 0 ]
    output_has "Hot sauce declined. Skipped."
    output_lacks "── Dotfiles ──"
    [ ! -e "$HOME/.zshrc" ]
    [ ! -e "$HOME/Library/LaunchAgents" ]
    output_has "Congrats! You're in formation!"
}

# A first run: no earlier slay log. The first-launch list is pinned here so
# editing the real swag/first-launch can't break these tests.
first_launch_machine() {
    rm -rf "$HOME/Library/Logs/formation"
    printf '1Password::sign in\nGoogle Chrome::sign in to both profiles\n\nNotInstalled::sign in\n' \
        > "$FORMATION/swag/first-launch"
    rm -f "$FORMATION/swag/daily/first-launch"
    mkdir -p "$HOME/Applications/1Password.app" "$HOME/Applications/Google Chrome.app"
}

@test "14. first run: opens every installed first-launch app at once, names the missing ones" {
    first_launch_machine
    run_slay
    [ "$status" -eq 0 ]
    called "open -a 1Password"
    called "open -a Google Chrome"
    not_called "open -a NotInstalled"
    output_has "1Password: sign in"
    output_has "Google Chrome: sign in to both profiles"
    output_has "Not installed: NotInstalled"
    output_has "gh auth login"
    output_has "./slay"
    # This run's log now exists, so the next run is not a first run.
    reset_log
    run_slay
    none_called "open -a"
}

@test "15. not a first run: an earlier slay log means nothing is opened" {
    first_launch_machine
    mkdir -p "$HOME/Library/Logs/formation"
    touch "$HOME/Library/Logs/formation/slay-20260101-000000.log"
    run_slay
    [ "$status" -eq 0 ]
    none_called "open -a"
    output_lacks "gh auth login"
}

@test "16. update mode never runs first-launch, even on a first run" {
    first_launch_machine
    cd "$FORMATION"
    run_clean ./slay update --check
    none_called "open -a"
    output_lacks "gh auth login"
}

# Roles. The lists are pinned here so moving a package between the real
# swag/, swag/daily/ and swag/server/ lists can't break these tests.
role_lists() {
    printf 'git\n' > "$FORMATION/swag/brews"
    printf 'emacs\n' > "$FORMATION/swag/daily/brews"
    printf 'tailscale\n' > "$FORMATION/swag/server/brews"
    rm -f "$FORMATION/swag/apps" "$FORMATION/swag/server/apps"
    printf '803453959::Slack\n' > "$FORMATION/swag/daily/apps"
    : > "$FAKE/brew-formulae"
    : > "$FAKE/mas-installed"
}

@test "R1. no ~/.formation-role: daily, installs swag/ and swag/daily/" {
    role_lists
    run_slay
    [ "$status" -eq 0 ]
    output_has "role: daily"
    called "brew install git"
    called "brew install emacs"
    not_called "brew install tailscale"
    called "mas install 803453959"
}

@test "R2. server role: installs swag/ and swag/server/, skips swag/daily/ and the App Store" {
    role_lists
    echo server > "$HOME/.formation-role"
    run_slay
    [ "$status" -eq 0 ]
    output_has "role: server"
    called "brew install git"
    called "brew install tailscale"
    not_called "brew install emacs"
    output_lacks "Installing apps from App Store"
    none_called "mas"
}

@test "R3. FORMATION_ROLE wins over ~/.formation-role" {
    role_lists
    echo server > "$HOME/.formation-role"
    run_slay FORMATION_ROLE=daily
    [ "$status" -eq 0 ]
    called "brew install emacs"
    not_called "brew install tailscale"
}

@test "R4. unknown role: names the valid ones, installs nothing, leaves no temp folder" {
    echo homeserver > "$HOME/.formation-role"
    run_slay
    [ "$status" -eq 1 ]
    output_has "Unknown role 'homeserver'"
    output_has "daily, server"
    none_called "brew"
}

@test "R5. the merged lists are removed when slay exits" {
    mkdir -p "$FAKE/tmp"
    run_slay TMPDIR="$FAKE/tmp"
    [ "$status" -eq 0 ]
    [ -z "$(ls -A "$FAKE/tmp")" ]
}
