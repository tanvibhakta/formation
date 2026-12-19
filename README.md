# Todo 

[] How do I get apps to use settings files I've stored on other platforms like iCloud and Dropbox during setup?
[] How do I copy over setting files for local terminal changes, such as my global gitignore and my bash profile?
[] How do I allow the option of only having certain libraries on certain machines? separate asset files entirely or a build step on each one? g
[] An uninstall step: offer to remove anything Homebrew or the App Store has installed that is no longer listed in swag/.

# 🐝 Formation <a href="https://www.patreon.com/minamarkham"><img src="https://c5.patreon.com/external/logo/become_a_patron_button@2x.png" width="100"></a>

![Let's get in formation](assets/formation.gif)
> Formation is a shell script to set up a macOS laptop for design and development.

It can be run multiple times on the same machine safely. It installs, upgrades, or skips packages based on what is already installed on the machine.

## Install

Download the script:

```sh
git clone git@github.com/minamarkham/formation.git && cd formation
```

Review the script (please don't run scripts you don't understand):

```sh
less slay steps/*
```

`slay` is a zsh script (macOS's default shell, so a fresh Mac can run it). It
runs the files in `steps/` in the order it lists them, one per chapter of
output; shared helpers live in `twirl`, and update mode's in `update` and
`changelog`.

Slay:

```sh
cd formation
./slay
```
Just follow the prompts and you’ll be fine. 👌

:warning: Warning: I advise against running [this script](slay) unless you understand what it’s doing to your computer.

I created this based on my own preferences; your mileage may vary.

Once the script is done, quit and relaunch Terminal.

It is highly recommended to run the script regularly to keep your computer up to date.

Every run (including `./slay update`) is also saved to `~/Library/Logs/formation/slay-<date>-<time>.log`; the newest 20 are kept. The first line of each run says which file. To review the latest: `less -R "$(ls -t ~/Library/Logs/formation/*.log | head -1)"`.

### A new Mac's first run

When that log folder holds no earlier run, slay treats the run as the Mac's first. At the end it opens every app in `swag/daily/first-launch` (one per line, `App Name::what it needs`) all at once, so every sign-in and permission prompt can be done in one sitting. Then it prints a checklist: what each app needs, which listed apps didn't install, and what's left in the terminal (`gh auth login`, then `./slay` again). This happens once per machine.

The App Store step can't check whether you're signed in, because `mas` 7 removed `mas account`. It tries each install and names the ones that fail. Sign in and run `./slay` again.

That's it! :sparkles:

## Commands

| Command | What it does | Changes anything? |
|---|---|---|
| `./slay` | Full setup: installs whatever in `swag/` is missing, adds hot sauce, then runs the update loop below. | Yes. Asks for your password once. |
| `./slay update` | Checks everything in `swag/` (plus nvm and Node) for a newer version. For each outdated item it shows the version jump, a `MAJOR` flag, and release notes, then asks "Update? [Y/n/f]". Enter means yes, `n` skips, and `f` opens every release's notes in `less` (`q` returns to the prompt). Skips every install step. | Everything you don't skip. |
| `./slay update --yes [<name>]` | Upgrades everything outdated (or one item) without showing notes or asking. | Yes. |
| `./slay update <name>` | The same, for one item: a formula or cask token (`gh`, `zoom`), an App Store app name or id (`Kindle`, `302584613`), a pnpm package, or `node`, `nvm`. | Unless you type `n`. |
| `./slay update --check` | Lists what's outdated, grouped by source, and what's listed in `swag/` but not installed. No prompts. Uses Homebrew's last-known versions. | No. |
| `./slay update --check --fresh` | The same, after a `brew update` so Homebrew's versions are current. | Only Homebrew's own package index. |
| `./slay update --changelogs [<name>]` | Prints the full release notes for everything outdated (or one item) as plain Markdown. Progress goes to stderr, so `./slay update --changelogs > notes.md` gives a clean file. | No. |
| `SLAY_DRY_RUN=1 ./slay update [<name>]` | Walks through the prompts, but prints each upgrade command instead of running it. | No. |
| `bats --jobs 10 tests/` | Runs the test suite against fake tools in a throwaway home folder (see [Tests](#tests)). | No. |

The update check takes about a minute before the first prompt, mostly asking Homebrew about each cask.

An app's version is read from the app itself in `/Applications`, not from Homebrew's record, because most apps update themselves. Homebrew then only offers an upgrade when it really has something newer.

Release notes come from, in order: a small hand-kept map of URLs for vendors whose changelog isn't worth scraping (webstorm, alfred, 1password, etc.), a GitHub releases page when the project's repo is known, a cask's own Sparkle appcast, the Mac App Store page, or finally the project's homepage - whichever resolves first. When one is fetchable, a short inline excerpt is shown alongside the link.

### Packages from a third-party tap

To install something that isn't in Homebrew's own catalogue, write its full name in `swag/brews` or `swag/casks`: `user/tap/name` (for example `fuzzyideas/tap/barglider`). `./slay` adds the tap and tells Homebrew to trust that one package, not the whole tap, before installing it. Use the same full name with `./slay update <name>`.

### Machine roles: laptops and the server

Each machine has a role, set by one word in `~/.formation-role`. With no file, the role is `daily`.

| Role | Installs | For |
|---|---|---|
| `daily` | `swag/<list>` and `swag/daily/<list>` | the laptops |
| `server` | `swag/<list>` and `swag/server/<list>` | the always-on Intel MacBook |

`swag/` itself holds only what every machine needs: the tools the server's services use (git, gh, tmux, ripgrep, Tailscale, the 1Password CLI, OrbStack). Laptops take `claude-code@latest` from `swag/daily/casks`; the server takes the stable `claude-code` from `swag/server/casks`. Desktop apps, App Store apps and the first-launch checklist live in `swag/daily/`. The role is shown in slay's banner. To make a machine the server:

```sh
echo server > ~/.formation-role
```

`FORMATION_ROLE=server ./slay update --check` tries a role for one run.

The server gets its own role because Homebrew moved Intel Macs to [Tier 3](https://docs.brew.sh/Support-Tiers) in September 2026. Homebrew builds no Intel bottles now, so every formula install or upgrade there compiles from source. Homebrew stops running on Intel entirely in September 2027.

### Pins

`swag/pins`, or `swag/<role>/pins`, lists what the update loop must not upgrade, one `name::why` per line. The name is a formula, cask, App Store app or pnpm package, `node` or `nvm`, or a whole source: `formula`, `cask`, `mas` or `pnpm`. Plain `./slay update`, `--yes` and `--check` skip pinned items and print one line per pin. Naming an item (`./slay update git`) upgrades it anyway.

The server pins `formula`, so a routine update never starts hours of compiling. When an upgrade matters, such as a security fix for git, upgrade that one by name.

Pin only what an upgrade has actually broken, and write down what broke, so the pin can be removed once it's fixed.

## What it sets up
The setup process will install:

<details>
<summary>Basic tools:</summary>

* [XCode Command Line Tools](https://developer.apple.com/xcode/downloads/) for developer essentials.
* [Git](https://git-scm.com/) for version control
* [Homebrew](http://brew.sh/) for managing operating system libraries.
</details>

<details>
<summary>Package Managers:</summary>

* [NVM](https://github.com/creationix/nvm/) for managing and installing multiple versions of [Node.js](http://nodejs.org/) and [npm](https://www.npmjs.org/)
* [Rbenv](https://github.com/sstephenson/rbenv) for managing versions of Ruby
* [Yarn](https://yarnpkg.com/en/) for managing JavaScript packages
</details>

<details>
<summary>CLI Tools & Utilities:</summary>

* [asciinema](https://asciinema.org/) for recording terminal sessions
* [Gulp](https://gulpjs.com/) the streaming build system
* [Hotel](https://github.com/typicode/hotel), a simple process manager for developers
* [Hub](http://hub.github.com/) for interacting with the GitHub API
* [hugo](https://gohugo.io/), an open-source static site generator
* [ImageMagick](http://www.imagemagick.org/) to create, edit, compose, or convert bitmap images
* [mas](https://github.com/mas-cli/mas) Mac App Store command line interface
* [Tig](https://github.com/jonas/tig) text-mode interface for git
* [Vagrant](https://www.vagrantup.com/) for development environments
</details>

### Apps

<details>
<summary>Productivity</summary>

* [Airmail](http://airmailapp.com/) for a better mail client.
* [Alfred](https://www.alfredapp.com/) for increased productivity and efficiency with macOS.
* [Fantastical](https://flexibits.com/fantastical) for a better calendar.
* [Things](https://culturedcode.com/things/) for getting things done.
</details>

<details>
<summary>Development</summary>

* [Dash](https://kapeli.com/dash) offline access to API documentation sets
* [ForkLift](https://www.binarynights.com/forklift/) FTP client
* [Hyper](https://hyper.is/) for an alternative terminal.
* [ImageOptim](https://imageoptim.com/mac) for image optimization.
* [Kaleidoscope](https://www.kaleidoscopeapp.com/) for a better diff tool.
* [Virtual Box](https://www.virtualbox.org/) powerful virtualization tool
* [Visual Studio Code](https://code.visualstudio.com/) IDE
</details>

<details>
<summary>Design</summary>

* [Affinity Designer](https://affinity.serif.com/en-us/designer/)
* [Affinity Photo](https://affinity.serif.com/en-us/photo/)
* [Sip](http://sipapp.io/) collect, organize & share your colors
* [Sketch](https://www.sketchapp.com/) for design.
</details>

<details>
<summary>Communication</summary>

* [Bear](http://www.bear-writer.com/) for writing and previewing markdown.
* [Skype](https://www.skype.com/en/) for free calls to friends and family.
* [Slack](https://slack.com/) where work happens.
* [Ulysses](https://ulyssesapp.com/) for long-form writing.
</details>

<details>
<summary>Utilities</summary>

* [1Password](https://1password.com/) for password management.
* [Divvy](http://mizage.com/divvy/) for better window management.
* [Encrypto](https://macpaw.com/encrypto) for securing files.
* [ExpressVPN](https://www.expressvpn.com/) for privacy.
* [HyperDock](https://bahoom.com/hyperdock/)
* [Karabiner](https://pqrs.org/osx/karabiner/) for keyboard mapping.
* [Renamer](https://renamer.com/) for easy file renaming.
</details>

<details>
<summary>Miscellaneous</summary>

* [Gifox](https://gifox.io/) for GIF making.
* [Rocket](http://matthewpalmer.net/rocket/) for Slack-like emojis.
* [Spotify](https://www.spotify.com/) for music.
* [VLC](http://www.videolan.org/) for a better media player.
</details>

<details>
<summary>Browsers</summary>

* [Blisk](https://blisk.io/) for cross-device web development.
* [Brave](https://brave.com/) for web browsing without ads.
* [Chrome](https://www.google.com/chrome/browser/desktop/) for fast and free web browsing.
* [Firefox](https://www.mozilla.org/en-US/firefox/new/) for web browsing and testing.
* [TorBrowser](https://www.torproject.org/projects/torbrowser.html.en) for super secret web browsing.
</details>

<sub>See [`swag`](swag) for the full list of apps that will be installed: [`swag/daily`](swag/daily) holds the laptop-only ones. Adjust it to your personal taste.</sub>

It should take less than 20 minutes to install (depends on your machine).

## 🌶 Just add `~/.hot-sauce`

![I got hot sauce in my bag](assets/hot-sauce.gif)

Your `~/.hot-sauce` is added at the end of the Formation script. Put your customizations there.
For example:

```sh
#!/usr/bin/env bash

SETUP_ROOT=$HOME/.setup

NERDFONTS_RELEASE=$(curl -L -s -H 'Accept: application/json' https://github.com/ryanoasis/nerd-fonts/releases/latest)
NERDFONTS_VERSION=$(get_github_version $NERDFONTS_RELEASE)

DIRECTORIES=(
    $HOME/Desktop/code
    $HOME/Desktop/design
    $HOME/Desktop/*dump
    $HOME/Desktop/GIFs
    $HOME/Desktop/projects
    $HOME/Desktop/screenshots
)

NERDFONTS=(
    SpaceMono
    Hack
    AnonymousPro
    Inconsolata
)

step "Making directories…"
for dir in ${DIRECTORIES[@]}; do
    mkd $dir
done

step "Installing fonts…"
for font in ${NERDFONTS[@]}; do
    if [ ! -d ~/Library/Fonts/$font ]; then
        printf "${indent}  [↓] $font "
        wget -P ~/Library/Fonts https://github.com/ryanoasis/nerd-fonts/releases/download/$NERDFONTS_VERSION/$font.zip --quiet;unzip -q ~/Library/Fonts/$font -d ~/Library/Fonts/$font
        print_in_green "${bold}✓ done!${normal}\n"
    else
        print_muted "${indent}✓ $font already installed. Skipped."
    fi
done
```

Write your customizations such that they can be run safely more than once.
See the `slay` script for examples.

Formation functions such as `step` and `link` can be used in your `~/.hot-sauce`.

## Tests

```sh
bats --jobs 10 tests/
```

Characterization tests for `slay`, `twirl`, `hot-sauce/setup.sh` and update mode
(`update`, `changelog`). Takes about 30 seconds.
Needs `bats-core` and `parallel` (both in `swag/brews`).

Each test runs a script as a subprocess against a throwaway `$HOME`, with fake
`brew`, `mas`, `git`, `launchctl`, `defaults` and friends first on `PATH`
(`tests/stubs/`). The real machine is never touched. The tests don't care what
shell the scripts are written in, so they also check a rewrite.

Prompts normally read `/dev/tty`. The tests set `FORMATION_TTY=/dev/stdin` and
pipe in answers; an unanswered prompt takes its default.

Tests named `BUG (pinned)` record current, buggy behaviour. When you fix one of
those bugs, its test fails: update that test on purpose.

## Known Issues
Cask does not recognize applications installed outside of Homebrew Cask – in the case that the script fails, you can either remove the application from the install list or uninstall the application causing the failure and try again.

## Acknowledgements

Inspiration and code was taken from many sources, including:

* [Mathias Bynens'](https://github.com/mathiasbynens) [dotfiles](https://github.com/mathiasbynens/dotfiles)
* thoughtbot's [laptop](https://github.com/thoughtbot/laptop/)

## 📜  License

Formation is customized for my own needs. It is free software, and may be redistributed under the terms specified in the [LICENSE] file.

[LICENSE]: LICENSE
