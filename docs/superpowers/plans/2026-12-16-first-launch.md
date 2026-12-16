# First Launch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On a Mac's first slay run, open every app that needs a sign-in or permission at once and print one checklist; pin Alfred 5; make the App Store step work with mas 7.

**Architecture:** `slay` sets `FIRST_RUN=1` when `~/Library/Logs/formation` has no `slay-*.log` before this run's log is created. A new `steps/first-launch`, run last in install mode, reads `swag/first-launch` and does nothing unless `FIRST_RUN=1`.

**Tech Stack:** zsh (slay, steps, twirl), bats tests with stubs.

**Spec:** `docs/superpowers/specs/2026-12-16-first-launch-design.md`

## Global Constraints

- App folder is `${FORMATION_APPDIR:-/Applications}` (tests set it).
- `swag/first-launch` lines: `App Name::what it needs`; blank lines ignored.
- Update mode (`./slay update ...`) never runs first-launch.

## Review Focus

- A machine that has run only `./slay update` before has a log, so it is not a first run. Pinned by the provisioned-machine default (a prior log exists).
- An app name with spaces ("Google Chrome") opens as one argument. Pinned in Task 1's test.
- A listed app that failed to install is named, not opened. Pinned in Task 1.
- An App Store install failure must not print "installed!". Pinned in Task 3.
- `alfred@5` must count as installed for `alfred@5` in swag, and update mode must not treat it as missing. Pinned in Task 2.

---

### Task 1: First-run detection and first-launch step

**Files:** Modify `slay` (log block, step list), `tests/test_helper.bash` (provisioned machines get a prior log). Create `steps/first-launch`, `swag/first-launch`, tests in `tests/slay.bats`.

- [ ] Test "first run: opens every installed first-launch app at once, names the missing ones": remove the prior log, create `$HOME/Applications/1Password.app` and `Google Chrome.app`, write a two-line-plus-missing list; assert `open -a 1Password`, `open -a Google Chrome`, output names the missing app and `gh auth login`.
- [ ] Test "not a first run: an earlier slay log means nothing is opened": `none_called "open -a"`, no checklist.
- [ ] Test "update mode never runs first-launch" with no prior log.
- [ ] Implement; run `bats --jobs 10 tests/`; commit.

### Task 2: Pin Alfred 5

**Files:** `swag/casks` (`alfred` -> `alfred@5`); check `tests/` for `alfred` assumptions.

- [ ] Change the list; run the suite; commit.

### Task 3: App Store step for mas 7

**Files:** `twirl` (`mas_setup` removed, `install_application_via_app_store` checks the exit status), `steps/app-store`, `tests/stubs/mas` (`FAKE_MAS_SIGNED_OUT=1` makes `install` fail), `tests/slay.bats` test 9.

- [ ] Test 9 becomes "App Store install fails (signed out): each failure named, one sign-in hint, no 'installed!'".
- [ ] Implement; run the suite; commit.
