#!/usr/bin/env zsh

###############################################################################
# HOT SAUCE 🔥
# Symlinks dotfiles, copies configs, imports plists, and sets up app prefs.
# Called by `slay` or run standalone.
###############################################################################

set -e

# ${(%):-%x}: the file being read, whether run directly or sourced by slay.
HOTSAUCE_DIR="$(cd "$(dirname "${(%):-%x}")" && pwd)"

# Source twirl helpers if available (when called from slay)
if type print_success &>/dev/null; then
    HAS_HELPERS=true
else
    HAS_HELPERS=false
    # Minimal fallback helpers
    print_success() { printf "  [✓] $1\n"; }
    print_success_muted() { printf "  [✓] $1 (skipped)\n"; }
    print_warning() { printf "  [!] $1\n"; }
    print_error() { printf "  [✗] $1\n"; }
    ask() {
        local prompt default reply
        if [ "${2:-}" = "Y" ]; then prompt="Y/n"; default=Y;
        elif [ "${2:-}" = "N" ]; then prompt="y/N"; default=N;
        else prompt="y/n"; default=; fi
        echo -n "  [?] $1 [$prompt] "
        read reply <"${FORMATION_TTY:-/dev/tty}"  # FORMATION_TTY: test suite only
        [ -z "$reply" ] && reply=$default
        case "$reply" in Y*|y*) return 0 ;; *) return 1 ;; esac
    }
fi

###############################################################################
# SYMLINK DOTFILES
# Links hot-sauce/dotfiles/<name> → ~/.<name>
###############################################################################
link_dotfile() {
    local src="$1"
    local name="$(basename "$src")"
    local dst="$HOME/.$name"

    # Skip the secrets template
    [[ "$name" == "secrets.template" ]] && return

    if [ -L "$dst" ] && [ "$(readlink "$dst")" = "$src" ]; then
        print_success_muted "$dst already linked"
    elif [ -e "$dst" ]; then
        if ask "$dst already exists. Overwrite with symlink?" N; then
            mv "$dst" "${dst}.backup"
            print_warning "Backed up $dst → ${dst}.backup"
            ln -s "$src" "$dst"
            print_success "Linked $src → $dst"
        else
            print_success_muted "$dst left unchanged"
        fi
    else
        ln -s "$src" "$dst"
        print_success "Linked $src → $dst"
    fi
}

echo ""
echo "  ── Dotfiles ──"
for file in "$HOTSAUCE_DIR"/dotfiles/*(N); do
    [ -f "$file" ] && link_dotfile "$file"
done

###############################################################################
# SECRETS TEMPLATE
# Creates ~/.secrets from template if it doesn't exist
###############################################################################
echo ""
echo "  ── Secrets ──"
if [ ! -f "$HOME/.secrets" ]; then
    cp "$HOTSAUCE_DIR/dotfiles/secrets.template" "$HOME/.secrets"
    print_warning "Created ~/.secrets from template — fill in your API keys!"
else
    print_success_muted "~/.secrets already exists"
fi

###############################################################################
# CONFIG DIRECTORIES
# Links hot-sauce/config/<app> → ~/.config/<app>
###############################################################################
link_config_dir() {
    local src="$1"
    local name="$(basename "$src")"
    local dst="$HOME/.config/$name"

    mkdir -p "$HOME/.config"

    if [ -L "$dst" ] && [ "$(readlink "$dst")" = "$src" ]; then
        print_success_muted "$dst already linked"
    elif [ -e "$dst" ]; then
        if ask "~/.config/$name already exists. Overwrite with symlink?" N; then
            mv "$dst" "${dst}.backup"
            print_warning "Backed up $dst → ${dst}.backup"
            ln -s "$src" "$dst"
            print_success "Linked $name → $dst"
        else
            print_success_muted "~/.config/$name left unchanged"
        fi
    else
        ln -s "$src" "$dst"
        print_success "Linked $name → $dst"
    fi
}

echo ""
echo "  ── Config directories ──"
for dir in "$HOTSAUCE_DIR"/config/*/(N); do  # (N): no match → empty, not an error
    [ -d "$dir" ] && link_config_dir "$dir"
done

###############################################################################
# GHOSTTY MACOS SHADOW CONFIG
# On macOS, ~/Library/Application Support/com.mitchellh.ghostty/ is loaded
# AFTER ~/.config/ghostty/, so anything there silently overrides the tracked
# config in this repo. Ghostty writes a template into it on first launch
# whenever it finds no config at all — which is exactly the state a new laptop
# is in before this script runs. Move it aside so the repo stays authoritative.
###############################################################################
echo ""
echo "  ── Ghostty shadow config ──"
GHOSTTY_SHADOW_DIR="$HOME/Library/Application Support/com.mitchellh.ghostty"
shadow_found=0
for shadow in "$GHOSTTY_SHADOW_DIR/config" "$GHOSTTY_SHADOW_DIR/config.ghostty"; do
    if [ -e "$shadow" ] && [ ! -L "$shadow" ]; then
        mv "$shadow" "${shadow}.backup"
        print_warning "Backed up $shadow → ${shadow}.backup"
        shadow_found=1
    fi
done
if [ "$shadow_found" -eq 0 ]; then
    print_success_muted "No shadowing config; ~/.config/ghostty is authoritative"
fi

###############################################################################
# SCRIPTS
# Links hot-sauce/bin/<name> → ~/.local/bin/<name> (on PATH via zprofile)
###############################################################################
echo ""
echo "  ── Scripts ──"
mkdir -p "$HOME/.local/bin"
for src in "$HOTSAUCE_DIR"/bin/*(N); do
    dst="$HOME/.local/bin/$(basename "$src")"
    if [ -L "$dst" ] && [ "$(readlink "$dst")" = "$src" ]; then
        print_success_muted "$(basename "$src") already linked"
    elif [ -e "$dst" ]; then
        print_warning "~/.local/bin/$(basename "$src") exists and is not ours; left unchanged"
    else
        ln -s "$src" "$dst"
        print_success "Linked $(basename "$src") into ~/.local/bin"
    fi
done

###############################################################################
# GH CLI CONFIG
# gh stores auth separately in hosts.yml, so config.yml is safe to symlink
###############################################################################
echo ""
echo "  ── gh CLI ──"
if [ -d "$HOTSAUCE_DIR/config/gh" ]; then
    mkdir -p "$HOME/.config/gh"
    src="$HOTSAUCE_DIR/config/gh/config.yml"
    dst="$HOME/.config/gh/config.yml"
    # -ef: the config-dir step usually links ~/.config/gh to the repo folder,
    # making dst the tracked file itself. Replacing it would destroy the repo copy.
    if [ "$dst" -ef "$src" ]; then
        print_success_muted "gh config.yml already linked"
    elif [ -e "$dst" ]; then
        if ask "~/.config/gh/config.yml exists. Overwrite?" N; then
            mv "$dst" "${dst}.backup"
            ln -s "$src" "$dst"
            print_success "Linked gh config.yml"
        else
            print_success_muted "gh config.yml left unchanged"
        fi
    else
        ln -s "$src" "$dst"
        print_success "Linked gh config.yml"
    fi
fi

###############################################################################
# ALFRED
# Point Alfred's sync folder at our repo copy, so workflow installs and
# preference changes land in git. GitHub Repos fetches its token from
# `gh auth token` at run time; never "log in" through that workflow, because
# that saves the token into its tracked info.plist.
###############################################################################
echo ""
echo "  ── Alfred ──"
if [ -d "$HOTSAUCE_DIR/alfred/Alfred.alfredpreferences" ]; then
    # Alfred 5 reads its sync folder from prefs.json and overwrites the
    # `defaults` syncfolder key on launch, so that key alone does nothing.
    # Alfred must be quit while prefs.json is edited, or it writes it back.
    alfred_prefs_json="$HOME/Library/Application Support/Alfred/prefs.json"
    alfred_target="$HOTSAUCE_DIR/alfred/Alfred.alfredpreferences"
    # Parse rather than grep: Alfred rewrites the file as `"current" : "\/Users\/…"`.
    if [ -f "$alfred_prefs_json" ] && python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1])).get("current") != sys.argv[2])' "$alfred_prefs_json" "$alfred_target" 2>/dev/null; then
        print_success "Alfred sync folder already $HOTSAUCE_DIR/alfred"
    else
        was_running=false
        pgrep -x Alfred &>/dev/null && was_running=true
        osascript -e 'tell application id "com.runningwithcrayons.Alfred" to quit' 2>/dev/null || true
        sleep 2
        mkdir -p "$(dirname "$alfred_prefs_json")"
        # A literal "~/..." path. Not ${HOTSAUCE_DIR/#$HOME/~}: bash >= 5.2
        # tilde-expands that replacement back to the absolute path.
        case "$HOTSAUCE_DIR" in
            "$HOME"/*) alfred_folder="~${HOTSAUCE_DIR#"$HOME"}/alfred" ;;
            *) alfred_folder="$HOTSAUCE_DIR/alfred" ;;
        esac
        python3 - "$alfred_prefs_json" "$alfred_target" "$alfred_folder" <<'PY'
import json, os, sys
path, target, folder = sys.argv[1:]
d = json.load(open(path)) if os.path.exists(path) else {}
d["current"] = target
d.setdefault("syncfolders", {})["5"] = folder
json.dump(d, open(path, "w"), indent=2)
PY
        defaults write com.runningwithcrayons.Alfred-Preferences syncfolder -string "$HOTSAUCE_DIR/alfred"
        $was_running && open -a "Alfred 5"
        print_success "Alfred sync folder set to $HOTSAUCE_DIR/alfred"
    fi
else
    print_warning "Alfred preferences not found in hot-sauce/alfred/"
fi

###############################################################################
# PLISTS (macOS preferences)
# Import app preferences via `defaults import`
###############################################################################
echo ""
echo "  ── macOS Preferences ──"
# A case, not `declare -A`: macOS /bin/bash is 3.2, which has no associative
# arrays, and a fresh Mac runs this before Homebrew's bash exists.
plist_domain() {
    case "$1" in
        rectangle.plist) echo "com.knollsoft.Rectangle" ;;
        betterdisplay.plist) echo "pro.betterdisplay.BetterDisplay" ;;
        ia-writer.plist) echo "pro.writer.mac" ;;
        imageoptim.plist) echo "net.pornel.ImageOptim" ;;
        transmission.plist) echo "org.m0k.transmission" ;;
    esac
}

for plist_file in "$HOTSAUCE_DIR"/plists/*.plist(N); do
    [ -f "$plist_file" ] || continue
    name="$(basename "$plist_file")"
    domain="$(plist_domain "$name")"
    if [ -n "$domain" ]; then
        defaults import "$domain" "$plist_file"
        print_success "Imported $name → $domain"
    else
        print_warning "Unknown plist: $name (no domain mapping)"
    fi
done

###############################################################################
# WEBSTORM / JETBRAINS
# Copy settings into the latest installed WebStorm version
###############################################################################
echo ""
echo "  ── WebStorm ──"
ws_dirs=( "$HOME/Library/Application Support/JetBrains/WebStorm"*(N/) )
LATEST_WS=""
if (( ${#ws_dirs} )); then
    LATEST_WS=$(printf '%s\n' "${ws_dirs[@]}" | sort -V | tail -1)
fi
if [ -n "$LATEST_WS" ]; then
    for settings_dir in keymaps codestyles options; do
        if [ -d "$HOTSAUCE_DIR/jetbrains/$settings_dir" ]; then
            cp -R "$HOTSAUCE_DIR/jetbrains/$settings_dir" "$LATEST_WS/"
            print_success "Copied $settings_dir → $(basename "$LATEST_WS")"
        fi
    done
else
    print_warning "No WebStorm installation found"
fi

###############################################################################
# CLAUDE CODE
# Symlinks skills, commands, hooks, and config into ~/.claude
###############################################################################
echo ""
echo "  ── Claude Code ──"
CLAUDE_SRC="$HOTSAUCE_DIR/claude"
CLAUDE_DST="$HOME/.claude"

if [ -d "$CLAUDE_SRC" ]; then
    mkdir -p "$CLAUDE_DST"

    # Symlink directories — new skills/commands/hooks created in ~/.claude will
    # live inside formation and be version-controlled automatically
    for dir in skills commands hooks; do
        src="$CLAUDE_SRC/$dir"
        dst="$CLAUDE_DST/$dir"
        [ -d "$src" ] || continue
        if [ -L "$dst" ] && [ "$(readlink "$dst")" = "$src" ]; then
            print_success_muted "~/.claude/$dir already linked"
        elif [ -e "$dst" ]; then
            if ask "~/.claude/$dir already exists. Replace with symlink?" N; then
                mv "$dst" "${dst}.backup"
                print_warning "Backed up $dst → ${dst}.backup"
                ln -s "$src" "$dst"
                print_success "Linked ~/.claude/$dir"
            else
                print_success_muted "~/.claude/$dir left unchanged"
            fi
        else
            ln -s "$src" "$dst"
            print_success "Linked ~/.claude/$dir"
        fi
    done

    # Symlink individual files
    for file in CLAUDE.md statusline-command.sh; do
        src="$CLAUDE_SRC/$file"
        dst="$CLAUDE_DST/$file"
        [ -f "$src" ] || continue
        if [ -L "$dst" ] && [ "$(readlink "$dst")" = "$src" ]; then
            print_success_muted "~/.claude/$file already linked"
        elif [ -e "$dst" ]; then
            if ask "~/.claude/$file already exists. Replace with symlink?" N; then
                mv "$dst" "${dst}.backup"
                print_warning "Backed up $dst → ${dst}.backup"
                ln -s "$src" "$dst"
                print_success "Linked ~/.claude/$file"
            else
                print_success_muted "~/.claude/$file left unchanged"
            fi
        else
            ln -s "$src" "$dst"
            print_success "Linked ~/.claude/$file"
        fi
    done

    # settings.json is built, not linked: it merges the public settings.json with
    # the gitignored settings.private.json. See build-settings.sh.
    if "$CLAUDE_SRC/build-settings.sh"; then
        print_success "Built ~/.claude/settings.json"
    else
        print_warning "~/.claude/settings.json has unsaved edits; left unchanged (see above)"
    fi
else
    print_warning "hot-sauce/claude not found. Skipping Claude Code setup."
fi

# Other agents read the shared instructions directly; Claude imports them from
# claude/CLAUDE.md, since Claude Code has no user-level AGENTS.md.
AGENTS_SRC="$HOTSAUCE_DIR/agents/AGENTS.md"
for dst in "$HOME/.codex/AGENTS.md" "$HOME/.gemini/GEMINI.md"; do
    [ -f "$AGENTS_SRC" ] || break
    mkdir -p "$(dirname "$dst")"
    if [ -L "$dst" ] && [ "$(readlink "$dst")" = "$AGENTS_SRC" ]; then
        print_success_muted "$dst already linked"
    elif [ -e "$dst" ]; then
        if ask "$dst already exists. Replace with symlink?" N; then
            mv "$dst" "${dst}.backup"
            print_warning "Backed up $dst → ${dst}.backup"
            ln -s "$AGENTS_SRC" "$dst"
            print_success "Linked $dst"
        else
            print_success_muted "$dst left unchanged"
        fi
    else
        ln -s "$AGENTS_SRC" "$dst"
        print_success "Linked $dst"
    fi
done

###############################################################################
# EXTERNAL SKILL SOURCES
# Some skills are symlinks into repos this one does not own. Git stores the
# link target verbatim, so on a fresh machine the skill dangles silently until
# its source repo exists. Clone the sources so the link resolves.
###############################################################################
echo ""
echo "  ── External skill sources ──"
clone_skill_source() {
    local dst="$1" url="$2" name="$(basename "$1")"

    if [ -d "$dst/.git" ]; then
        print_success_muted "$name already cloned"
    elif [ -e "$dst" ]; then
        print_warning "$dst exists but is not a git repo. Leaving it alone."
    elif GIT_TERMINAL_PROMPT=0 git clone --quiet "$url" "$dst" 2>/dev/null; then
        print_success "Cloned $name → $dst"
    else
        print_warning "Could not clone $url. The learn skill will not work until you clone it manually."
    fi
}

clone_skill_source "$HOME/Code/tanvi-learning" "git@github.com:tanvibhakta/tanvi-learning.git"
# Private: this repo is public, so skills naming internal systems live here.
clone_skill_source "$HOME/Code/formation-private" "git@github.com:tanvibhakta/formation-private.git"

###############################################################################
# HAMMERSPOON
# Symlinks init.lua so config edits land in the repo, not in ~/.hammerspoon.
# Reload the config from the Hammerspoon menu bar after first link.
###############################################################################
echo ""
echo "  ── Hammerspoon ──"
HS_SRC="$HOTSAUCE_DIR/hammerspoon/init.lua"
HS_DST="$HOME/.hammerspoon/init.lua"

if [ -f "$HS_SRC" ]; then
    mkdir -p "$HOME/.hammerspoon"
    if [ -L "$HS_DST" ] && [ "$(readlink "$HS_DST")" = "$HS_SRC" ]; then
        print_success_muted "~/.hammerspoon/init.lua already linked"
    elif [ -e "$HS_DST" ]; then
        if ask "~/.hammerspoon/init.lua already exists. Replace with symlink?" N; then
            mv "$HS_DST" "${HS_DST}.backup"
            print_warning "Backed up $HS_DST → ${HS_DST}.backup"
            ln -s "$HS_SRC" "$HS_DST"
            print_success "Linked ~/.hammerspoon/init.lua"
        else
            print_success_muted "~/.hammerspoon/init.lua left unchanged"
        fi
    else
        ln -s "$HS_SRC" "$HS_DST"
        print_success "Linked ~/.hammerspoon/init.lua"
    fi
else
    print_warning "hot-sauce/hammerspoon/init.lua not found. Skipping."
fi

###############################################################################
# MUESLI
# Muesli rewrites config.json in place, which would replace a symlink, so the
# tracked settings are merged over the live file instead (tracked keys win;
# API keys and per-machine state stay as they are). Muesli must be quit first,
# or it overwrites the merge on its next save. This never quits it for you:
# quitting mid-meeting discards the recording. Refresh the tracked copy with
# hot-sauce/muesli/export.sh. On a fresh Mac, finish Muesli's onboarding first
# and rerun this, so onboarding can't reset the hotkeys.
###############################################################################
echo ""
echo "  ── Muesli ──"
MUESLI_SRC="$HOTSAUCE_DIR/muesli/config.json"
MUESLI_DIR="$HOME/Library/Application Support/Muesli"
MUESLI_DST="$MUESLI_DIR/config.json"

if [ ! -f "$MUESLI_SRC" ]; then
    print_warning "hot-sauce/muesli/config.json not found. Skipping."
elif [ -f "$MUESLI_DST" ] && [ "$(jq -S . "$MUESLI_DST")" = "$(jq -S -s '.[0] * .[1]' "$MUESLI_DST" "$MUESLI_SRC")" ]; then
    print_success_muted "Muesli settings already applied"
elif pgrep -x Muesli &>/dev/null; then
    print_warning "Muesli is running. Quit it and rerun to apply its settings."
else
    mkdir -p "$MUESLI_DIR"
    if [ -f "$MUESLI_DST" ]; then
        cp "$MUESLI_DST" "$MUESLI_DST.backup"
        jq -s '.[0] * .[1]' "$MUESLI_DST.backup" "$MUESLI_SRC" > "$MUESLI_DST"
    else
        cp "$MUESLI_SRC" "$MUESLI_DST"
    fi
    print_success "Applied Muesli settings"
fi

###############################################################################
# LAUNCH AGENTS
# Scheduled jobs. launchd, not cron: cron drops runs while the Mac sleeps,
# launchd runs a missed StartCalendarInterval job on wake. launchd does not
# expand ~ or $HOME, so each plist is rendered with absolute paths into
# ~/Library/LaunchAgents and reloaded only when the rendered file changed.
###############################################################################
echo ""
echo "  ── Launch agents ──"
LA_DST_DIR="$HOME/Library/LaunchAgents"
mkdir -p "$LA_DST_DIR" "$HOME/Library/Logs"
for template in "$HOTSAUCE_DIR"/launchagents/*.plist(N); do
    [ -f "$template" ] || continue
    name="$(basename "$template")"
    label="${name%.plist}"
    dst="$LA_DST_DIR/$name"
    rendered="$(sed -e "s|__HOTSAUCE__|$HOTSAUCE_DIR|g" -e "s|__HOME__|$HOME|g" "$template")"

    if [ -f "$dst" ] && [ "$(cat "$dst")" = "$rendered" ] \
        && launchctl print "gui/$(id -u)/$label" &>/dev/null; then
        print_success_muted "$label already loaded"
        continue
    fi

    printf '%s\n' "$rendered" > "$dst"
    launchctl bootout "gui/$(id -u)/$label" &>/dev/null || true
    if launchctl bootstrap "gui/$(id -u)" "$dst"; then
        print_success "Loaded $label"
    else
        print_error "Could not load $label (disabled? see: launchctl print-disabled gui/$(id -u))"
    fi
done

###############################################################################
# MACOS SYSTEM DEFAULTS
###############################################################################
echo ""
echo "  ── macOS System Defaults ──"
if [ -f "$HOTSAUCE_DIR/macos-defaults.sh" ]; then
    bash "$HOTSAUCE_DIR/macos-defaults.sh"
else
    print_warning "macos-defaults.sh not found. Skipping."
fi

###############################################################################
# DONE
###############################################################################
echo ""
print_success "Hot sauce applied! 🔥"
