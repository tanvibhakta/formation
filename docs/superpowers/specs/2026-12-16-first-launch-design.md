# First launch on a new Mac

## Why

Setting up the Mac mini and the MacBook Air each ended with the same
hand-work: opening every app that needs a sign-in or a macOS permission.
Tanvi wants that hand-work done for her, once per machine, all at once, so
her time at a new Mac goes on the sign-ins themselves.

## Decisions (Tanvi's)

- **Once per machine**, not a per-app "is it set up yet?" check.
- **New machine = no earlier slay log.** slay already saves every run to
  `~/Library/Logs/formation/slay-*.log`. If none exists when a run starts,
  this is the machine's first run. The Big MacBook Pro, the mini and the Air
  all have logs, so they never trigger it.
- **All at once, no walkthrough.** Open every app together, then print one
  checklist.
- **No command to run it by hand.**

## Approaches considered

1. Earlier slay log as the signal (picked): no new state; existing machines
   are left alone. Deleting the log folder makes the next run look first.
2. A dedicated marker file: more explicit, but would fire on every existing
   machine unless it also checked the logs, so two signals instead of one.
3. Ask "is this a new machine?": never wrong, but a prompt on every run.

## Design

- `slay` decides `FIRST_RUN=1` before it creates this run's log.
- New step `steps/first-launch`, last in install mode (after the update
  loop, so its prompts are done before apps grab the screen). It does
  nothing unless `FIRST_RUN=1`.
- `swag/first-launch`: one app per line, `App Name::what it needs`, in the
  order to deal with them (1Password first). The name is the `.app` name in
  `/Applications`.
- The step opens every listed app that is installed, then prints a checklist:
  each opened app and what it needs, the listed apps that are not installed,
  and the terminal steps: `gh auth login`, sign in to the App Store, then run
  `./slay` again (retries failed downloads, installs App Store apps, clones
  the private skill repos).
- Update mode never runs it.

## Fixes found while setting up the Air (same branch, separate commits)

- **Pin Alfred 5.** Tanvi's Powerpack licence is for Alfred 5 and she is not
  upgrading. `swag/casks` lists `alfred`, which now installs Alfred 6. Use the
  `alfred@5` cask, which stays on 5.x.
- **App Store sign-in check.** `mas` 7 removed `mas account`, so `mas_setup`
  always failed and the App Store step always skipped. `mas` 7 offers no way
  to ask about sign-in (`mas config` has no account), so drop the gate: try
  each install, check its exit status, and name failures with a sign-in hint.
  Today the helper prints "installed!" even when `mas install` fails.

## Not included

Per-app set-up checks; a step-by-step walkthrough; a manual command;
uninstalling Alfred 6 from the mini and the Big MacBook Pro (their call).
