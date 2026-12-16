#!/usr/bin/env bash

###############################################################################
# PHOTO CULL TOOLCHAIN
#
# Sets up a Mac to cull a Google Photos Takeout locally:
# 1. CLI tools: exiftool (metadata), ffmpeg (video frames), uv (Python).
# 2. Python env (.venv, Python 3.13) with torch, transformers, timm, pillow-heif.
# 3. Downloads both NSFW models and smoke-tests them on a macOS wallpaper.
# 4. Downloads the culling-trial installers (digiKam, Aftershoot) to
#    ~/Downloads/photo-cull-apps. Installing them, and Excire's trial, are
#    manual: see README.
#
# Run it on the machine that holds the photos, never on the laptop (no space).
# Safe to run repeatedly. Every step checks before it acts.
###############################################################################

set -euo pipefail

cd "$(dirname "$0")"

DIGIKAM_VERSION="9.2.0"
DIGIKAM_PKG="digiKam-${DIGIKAM_VERSION}-Qt6-MacOS-arm64.pkg"
DIGIKAM_URL="https://download.kde.org/stable/digikam/${DIGIKAM_VERSION}/${DIGIKAM_PKG}"
AFTERSHOOT_URL="https://download.aftershoot.com/production/aarch64-macos/AfterShoot-mac-latest-2.26.0.dmg"
APPS_DIR="$HOME/Downloads/photo-cull-apps"

if ! type print_success &>/dev/null; then
    print_success() { printf "  [✓] %s\n" "$1"; }
    print_warning() { printf "  [!] %s\n" "$1"; }
    print_error() { printf "  [✗] %s\n" "$1"; }
fi

###############################################################################
# CLI TOOLS
###############################################################################
for formula in exiftool ffmpeg uv; do
    if command -v "$formula" &>/dev/null; then
        print_success "$formula already installed"
    else
        brew install "$formula"
        print_success "$formula installed"
    fi
done

# Homebrew can upgrade a library ffmpeg links (x265) without rebuilding ffmpeg,
# leaving a binary that is installed but will not start.
if ! ffmpeg -version &>/dev/null; then
    brew upgrade ffmpeg || brew reinstall ffmpeg
    ffmpeg -version &>/dev/null || { print_error "ffmpeg is installed but does not run"; exit 1; }
    print_success "ffmpeg repaired"
fi

###############################################################################
# PYTHON ENV + MODELS
###############################################################################
# uv.lock pins every package; .python-version pins 3.13 because torch wheels
# lag new CPython releases and Homebrew's python3 is usually too new.
uv sync --frozen
print_success "Python env synced (.venv)"

wallpaper="/System/Library/Desktop Pictures/Mac Blue.heic"
if [ ! -f "$wallpaper" ]; then
    wallpaper="$(find "/System/Library/Desktop Pictures" -name '*.heic' | head -1)"
fi
# First run downloads both models into ~/.cache/huggingface.
if out="$(uv run smoke_models.py "$wallpaper" 2>/dev/null)"; then
    print_success "Both NSFW models load and run: $out"
else
    print_error "Model smoke test failed; run: uv run smoke_models.py \"$wallpaper\""
    exit 1
fi

###############################################################################
# CULLING-TRIAL INSTALLERS
###############################################################################
mkdir -p "$APPS_DIR"

# KDE redirects to a mirror, sometimes over plain HTTP, so check the file
# against the checksum download.kde.org publishes before trusting it.
digikam_ok() {
    local want
    want="$(curl -fsSL "${DIGIKAM_URL}.sha256" | awk '{print $1}')"
    [ -n "$want" ] && [ "$(shasum -a 256 "$APPS_DIR/$DIGIKAM_PKG" | awk '{print $1}')" = "$want" ]
}
if [ -f "$APPS_DIR/$DIGIKAM_PKG" ] && digikam_ok; then
    print_success "digiKam installer present and checksum verified"
else
    curl -fL -o "$APPS_DIR/$DIGIKAM_PKG" "$DIGIKAM_URL"
    if digikam_ok; then
        print_success "digiKam installer downloaded and checksum verified"
    else
        rm -f "$APPS_DIR/$DIGIKAM_PKG"
        print_error "digiKam checksum mismatch; deleted the download"
        exit 1
    fi
fi

# Aftershoot publishes no checksum; a size match against the server at least
# catches a partial download (hdiutil imageinfo accepts a truncated .dmg).
aftershoot_dmg="$APPS_DIR/$(basename "$AFTERSHOOT_URL")"
aftershoot_ok() {
    local want
    want="$(curl -fsSIL "$AFTERSHOOT_URL" | awk 'tolower($1)=="content-length:"{n=$2} END{print n+0}')"
    [ "$want" -gt 0 ] && [ "$(stat -f %z "$aftershoot_dmg" 2>/dev/null || echo 0)" -eq "$want" ]
}
if aftershoot_ok; then
    print_success "Aftershoot installer present and complete"
else
    curl -fL -o "$aftershoot_dmg" "$AFTERSHOOT_URL"
    if aftershoot_ok; then
        print_success "Aftershoot installer downloaded"
    else
        print_error "Aftershoot download is incomplete"
        exit 1
    fi
fi

print_warning "Manual: install digiKam (.pkg, unnotarized: System Settings > Privacy & Security > Open Anyway)"
print_warning "Manual: install Aftershoot (.dmg); its trial needs an account"
print_warning "Manual: Excire Foto trial via https://excire.com/en/trial/ (asks for your email)"
