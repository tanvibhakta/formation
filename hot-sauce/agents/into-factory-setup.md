# into factory: Tanvi's local harness

What supports the rules in [into-factory.md](into-factory.md), on the Mac mini.
From factory issue #720 (Alt-AI-Inc/into-software-factory). Nothing here holds a secret.

## Where the rules load

Formation links `~/.codex/AGENTS.md` to the shared `agents/AGENTS.md` and imports it
from Claude’s user instructions. The shared file directs factory roles to read
`~/Code/formation/hot-sauce/agents/into-factory.md` in the main Formation checkout.
This also covers worktrees outside `~/Code/alt.inc`. Include that path in delegated
briefs because T3 children receive only their task.

The polling hook and Bash allow rule below belong to Claude Code. T3 Codex threads
follow the written rules and use T3’s PR watches. The sign-in job checks the listed
local tools independently of T3 thread state.

## Foreground polling hook

`claude/hooks/block-foreground-poll.sh` refuses a foreground `until …; do sleep …; done`
or `while …; sleep` loop and points to `run_in_background` or `gh event listen`.
Claude Code itself (2.1.337) refuses only a standalone `sleep N`; loops and
`sleep N && …` chains ran until their timeout. Tests: `tests/claude-hooks.bats`.

## Morning sign-in check

`jobs/signin-check.sh`, run by `launchagents/com.tanvi.signin-check.plist` at 08:30 on
weekdays. It checks, with each tool's own status command and nothing that signs in:

| Sign-in | Check |
| --- | --- |
| Admin MCP Dev, staging, prod (includes Google consent) | `claude mcp list` from into: `into-v2`, `into-v2-staging`, `into-v2-prod` show Connected |
| 1Password, as builders use it | the service account token in the Keychain passes `op user get --me` |
| Codex | `codex login status` |
| GitHub | `gh auth status` |

If anything is missing it sends one Telegram message (through `hermes send`) listing
all of it; otherwise it stays quiet. It skips machines with no `factory.local.json`.
By hand: `hot-sauce/jobs/signin-check.sh --dry-run`. Log: `~/Library/Logs/signin-check.log`.

## Paid evals and the 1Password service account

Builders start a paid eval only through `paid-eval` (`hot-sauce/bin`, linked into
`~/.local/bin`), with a Claude Code allow rule (`Bash(paid-eval *)`):

```sh
paid-eval eval:guards --cap-usd 5 --pr 2601 -- --repeat 3
```

It refuses without an into `eval:*` script name and a cap, runs from an into checkout,
and appends one JSON line per run to `~/Library/Logs/paid-evals.jsonl` (script, cap,
runner cost, over-cap flag, PR, branch, exit). into's evals cannot yet stop partway at
a cap, so the cap is checked against the printed runner spend after the run.

The keys come from the existing 1Password service account **mac-mini-agents**, with access
to the `alt.inc` vault (whether that access is read-only is not visible from the CLI; check it under Developer > Directory). Its token is in the login Keychain as the generic password
`op-service-account-mini`. `paid-eval` puts the token in the environment of the one
`op run` command only, with `CF_AIG_TOKEN` and `JEV_API_KEY` set to `op://` references
to the two items' `credential` fields. into's eval scripts read keys from the
environment before `secrets.dev.json`, and `op run` masks them in output.

This account can read the whole `alt.inc` vault, not only the eval keys; Tanvi chose to
use it as is (10 Dec 2026). A narrower account would need a new vault holding just the
two keys and a new service account, since 1Password cannot change an account's vault
access after it is created.

To set it up again on a new machine:

1. Create a service account at 1Password.com: **Developer > Directory > Other > Create
   a Service Account**, with read-only access to the vault holding the keys. By default
   only owners and admins can create one. Save the token in 1Password; it is shown once.
2. Store the token in the Keychain without putting it on the command line:
   `security add-generic-password -a "$USER" -s op-service-account-mini -U -w`
   (paste it at the prompt). Click **Always Allow** the first time a background job
   reads it.
3. Check it without printing a secret:
   `OP_SERVICE_ACCOUNT_TOKEN="$(security find-generic-password -s op-service-account-mini -w)" op user get --me`
   should show `SERVICE_ACCOUNT` and `ACTIVE`.
4. Store `CF_REF` and `JEV_REF` as JSON string fields in the private file
   `~/.config/paid-eval/refs.json` (mode 600). Use `op://<vault>/<item>/credential`
   references for the respective keys. Keep the file on the Mac.

Tests: `tests/paid-eval.bats` (stubbed `op` and `bun`; no paid run, no 1Password read).
