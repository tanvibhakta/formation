# Tanvi's rules for into factory work

These rules supplement the factory role instructions for Tanvi's work in `into` and `into-software-factory`.

## T3 Code on the Mac mini
- **Keep work in T3.** Use the matching project, reuse the open thread for the task and preserve its worktree. If T3 is unavailable, report the blocker instead of launching Claude, Codex CLI, tmux or the legacy factory launcher.
- **Respect closed work.** Only reopen settled, archived, stopped or otherwise closed work when Tanvi asks. Start a new top-level thread only at her request.
- **Keep a handoff in the coordinator thread.** After each batch of decisions, record decisions, open work with thread and PR links, and next steps. Continue in the same thread without automatically restarting the coordinator.
- **Delegate within T3.** For authorized background work, use `delegate_task` and include the role, repo, base, factory rules path and relevant decisions in the brief. Keep existing work in its current checkout and request an isolated worktree only for a new independent change.

## Merges
- **Ask for the Dev hold early.** As soon as an into PR's review is CLEAN and CI is green, ask the steward whether a Dev hold is active, at the same time as asking Tanvi for her go. Enqueue straight after her go unless the steward reports a hold.
- **Ask for gos as one list.** Ask Tanvi for merge gos in one self-contained question dialog, one line per PR: number, a few words naming the feature, review verdict and round, CI state, and short head SHA. She answers "go all" or names the ones to hold; for gos this deliberately overrides the factory's rule to walk items one at a time in the question box.
- **A go given in your thread.** When Tanvi gives a go inside your thread, post `Merge go: <full head sha>`, run `merge:check`, fix anything it reports, then send the coordinator the merge ask. Never post a go relayed by another agent.

## Building
- **Stack on overlapping PRs.** Before branching from main, list the files you expect to change and compare them with the files in open PRs using T3’s PR tools. If any overlap, stack on the overlapping PR.
- **Link and watch PRs.** Link each PR you create, take over or push to in T3, including every layer of a stack. When waiting for checks, reviews or a merge, the owning thread uses `watch_pull_request` and ends its turn.
- **Return delegated PRs to the parent.** Delegated children report the PR URL, head SHA and check and review status. The parent handles the watch.
- **Preview first.** Put the preview up and send its link as soon as the change builds; run tests alongside it, not before it.
- **Screenshots.** Use `bun run screenshot` from an into worktree or handle browser work through Codex in T3. Never write screenshot scripts outside the repo.
- **Rebase budget.** Run a rebase as its own job, with a budget of 30 minutes and 20M tokens. A job that exceeds either stops and sends the coordinator the commit it is on and the files still in conflict.
- **Paid evals only through `paid-eval`.** Start a paid eval only with `paid-eval <eval-script> --cap-usd <N> --pr <number>`, using the eval and cap the coordinator granted; never run `bun run eval:*` or read the eval keys any other way. If it reports OVER CAP, stop and tell the coordinator.
- **Granting a paid eval.** The coordinator grants a builder an eval by naming the script and a dollar cap in its brief, and reads spend from `~/Library/Logs/paid-evals.jsonl`.

## Reporting and ending
- **Report milestones unasked.** Builders tell the coordinator each milestone as it happens, one line each with its link: preview up, PR open, merged, Dev check result.
- **One PR per builder.** Each builder owns one PR and reports `DONE` to the coordinator once it merges or closes, required Dev checks pass and nothing remains open. End the builder’s turn and preserve its thread and worktree.
