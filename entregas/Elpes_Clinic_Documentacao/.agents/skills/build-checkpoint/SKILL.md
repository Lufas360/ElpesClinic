---
name: build-checkpoint
description: Build one approved checkpoint through the gate loop (tests first, then G1 behavior, G2 UI review, G3 two adversarial reviews, then author sign-off) on its own stacked GitButler branch. Also publish the finished stack as draft PRs and address review feedback. Use after plan-checkpoints, when asked to implement, continue, publish or fix review comments on a TEE-<n> stack.
---

# Build a checkpoint

An attempt may be wrong, but it can't move on until every gate passes. You may retry as often as you need. You may never mark a gate passed that didn't pass, skip one, or weaken a test to make it pass. If a gate seems wrong, record that in the evidence and ask the human.

Before starting, read [review-rules.md](../../../docs/engineering/review-rules.md), [lessons/](../../../docs/engineering/lessons), the spec (`specs/features/TEE-<n>-*.md`) and the part of the reference this checkpoint touches.

Keep artifacts in `.gates/<branch-with-slashes-as-dashes>/`, for example `.gates/tee-40-2-sidebar-nav/`. Record every command, verdict and round in its `evidence.md`.

## The loop, once per checkpoint

1. **Branch.** Checkpoint 1: `but commit -b tee-<n>/1-<slug> …` creates the branch at your first commit. Checkpoint k > 1: first run `but branch new tee-<n>/<k>-<slug> --above tee-<n>/<k-1>-<slug>`, so it stacks on the previous checkpoint. For exact syntax, see the `gitbutler` skill.
2. **Tests first.** Turn this checkpoint's test cases from the spec into tests before implementing. If your agent supports it, have a fresh-context subagent write them from the spec and the reference only; it looks for edge cases the implementer would skip. Confirm the new tests fail. If this checkpoint creates the test runner itself (for example, the first checkpoint of TEE-40), set up the runner and `npm run gate` first, then write the failing tests.
3. **Implement** only this checkpoint, following the rules and lessons. Commit locally on the checkpoint branch (`but commit -b <branch> -m "type(scope): summary (TEE-<n>)" <ids>`). Put checkpoint 1's spec file in the same commit. Until sign-off, amend fixes into this commit (`but absorb` or `but amend -t <branch> <ids>`) instead of adding fixup commits.
4. **G1 Behavior.** Run `npm run gate` (typecheck, lint, tests and build). It must exit 0, and every test case for this checkpoint must pass. A change with no executable code (docs, config, templates) records `N/A: no executable code`. Code that `npm run gate` doesn't cover records the command that tested it. Code with no way to test it goes to the human.
5. **G2 UI review**, when UI files changed.
   1. Capture the reference and the implementation in matched states. Use `npm run shots -- <state>`, or follow the capture rules in [ui-review.md](../review-gates/references/ui-review.md) until it exists.
   2. Give a **fresh-context** vision-capable reviewer the `review-gates` UI protocol, the screenshot pairs and the scope (what this checkpoint built).
   3. `INVALID` means recapture in matched states. `CHANGES` means fix every blocker, then rerun G1 and G2.
6. **G3 Adversarial review.** Save the diff: `git diff <parent>...<branch> > .gates/<dir>/diff.patch`. Use three dots, and make the parent the previous checkpoint branch, or `origin/main` for checkpoint 1.
   1. Run **two independent reviewers** with fresh context, from different model families when available. Follow [review-gates](../review-gates/SKILL.md): Claude Code uses a subagent plus `codex exec -s read-only`, Codex uses `codex exec` plus `claude -p`, and any other agent uses whatever gives a fresh session. Reviewers never see your reasoning or each other's output.
   2. Fix every blocker. For each note, fix it or write a one-line rebuttal in the evidence.
   3. If you fixed anything, rerun G1, and G2 too if anything visible changed. Then run G3 again, giving each reviewer only its own prior findings plus your rebuttals, until **both** return `APPROVE`.
   4. After 5 rounds without convergence, stop and ask the human. Don't loosen the gate.
7. **G4a Sign-off.** Show the human a short summary, how to run it, the reference to compare against, and the evidence. In *supervised* mode, wait for their approval before the next checkpoint. In *batch* mode, continue up to 3 checkpoints, then ask.
8. **Next checkpoint:** go back to step 1.

## Publish (only when the human asks)

1. `but pr new <top-branch> --draft -t` pushes the whole stack and creates its PRs bottom-up. Never use `gh pr create`.
2. For each PR, write the body from [the PR template](../../../.github/pull_request_template.md) with real evidence, then run `gh pr edit <n> --body-file .gates/<dir>/pr-body.md`. If GitButler added a stack section to the body, keep it unchanged. For UI checkpoints, ask the human to drag the key screenshot pairs into the PR description on GitHub; agents can't upload images there.
3. When the human says the stack is ready: `but pr set-ready <branch>` for each branch. CI then runs `pr-policy`, `codeowners` (which requests owner reviews) and `G1`. Fix a red `pr-policy`; don't argue with it.

## Address review feedback

1. **Collect** everything: `gh pr view <n> --comments`, review threads (`gh api repos/{owner}/{repo}/pulls/<n>/comments`) and CI results (`gh pr checks <n>`).
2. **Fix each item in the checkpoint it belongs to.** A fix for a lower checkpoint goes into that branch (`but amend -t <branch> <ids>`); GitButler restacks the branches above it.
3. **Rerun the gates** for every checkpoint you changed: G1, G2 if anything visible changed, then G3 until both reviewers approve.
4. **Write it down once.** If the feedback applies beyond this PR, add `docs/engineering/lessons/<area>-<slug>.md` ([format](../../../docs/engineering/lessons/README.md)) in the same checkpoint.
5. **Re-request review:**
   1. Update the PR's evidence.
   2. Run `but push <top-branch>`.
   3. Reply to each comment with what changed, or a reasoned rebuttal. The person who raised a blocking finding decides on the rebuttal, and a maintainer settles any disagreement.
   4. Re-request review with `gh pr edit <n> --add-reviewer <login>`.
