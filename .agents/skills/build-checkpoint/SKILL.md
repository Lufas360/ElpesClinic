---
name: build-checkpoint
description: Build one approved checkpoint (tests first, implement, `npm run gate`) on its own stacked GitButler branch. Also publish the finished stack as draft PRs and address review feedback. Use after plan-checkpoints, when asked to implement, continue, publish or fix review comments on a TEE-<n> stack.
---

# Build a checkpoint

You may retry as often as you need. Never report a check as passed that didn't pass, and never weaken a test to make it pass. If the gate seems wrong, ask the human.

Before starting, read [review-rules.md](../../../docs/engineering/review-rules.md), [lessons/](../../../docs/engineering/lessons), the spec (`specs/features/TEE-<n>-*.md`) and the part of the reference this checkpoint touches.

## The loop, once per checkpoint

1. **Branch.** Checkpoint 1: `but commit -b tee-<n>/1-<slug> …` creates the branch at your first commit. Checkpoint k > 1: first run `but branch new tee-<n>/<k>-<slug> --above tee-<n>/<k-1>-<slug>`, so it stacks on the previous checkpoint. For exact syntax, see the `gitbutler` skill.
2. **Tests first.** Turn this checkpoint's test cases from the spec into tests before implementing. If your agent supports it, have a fresh-context subagent write them from the spec and the reference only; it looks for edge cases the implementer would skip. Confirm the new tests fail. If this checkpoint creates the test runner itself (for example, the first checkpoint of TEE-40), set up the runner and `npm run gate` first, then write the failing tests.
3. **Implement** only this checkpoint, following the rules and lessons. Commit locally on the checkpoint branch (`but commit -b <branch> -m "type(scope): summary (TEE-<n>)" <ids>`). Put checkpoint 1's spec file in the same commit. Until sign-off, amend fixes into this commit (`but absorb` or `but amend -t <branch> <ids>`) instead of adding fixup commits.
4. **Gate.** Run `npm run gate`. It must exit 0, and every test case for this checkpoint must pass. Code that it doesn't cover needs its own test command; say which in the PR.
5. **UI changes:** compare the result with the reference on desktop and mobile, and fix what differs.
6. **AI review (optional).** When the human asks for one, use the [review-gates](../review-gates/SKILL.md) skill.
7. **Show the human** a short summary and how to run it. In *supervised* mode, wait for their approval before the next checkpoint. In *batch* mode, continue up to 3 checkpoints, then ask.
8. **Next checkpoint:** go back to step 1.

## Publish (only when the human asks)

1. `but pr new <top-branch> --draft -t` pushes the whole stack and creates its PRs bottom-up. Never use `gh pr create`.
2. For each PR, write the body from [the PR template](../../../.github/pull_request_template.md) then run `gh pr edit <n> --body-file <file>`. If GitButler added a stack section to the body, keep it unchanged. For UI changes, ask the human to add screenshots to the description; agents can't upload images there.
3. When the human says the stack is ready: `but pr set-ready <branch>` for each branch. CI then runs `npm run gate` and requests owner reviews.

## Address review feedback

1. **Collect** everything: `gh pr view <n> --comments`, review threads (`gh api repos/{owner}/{repo}/pulls/<n>/comments`) and CI results (`gh pr checks <n>`).
2. **Fix each item in the checkpoint it belongs to.** A fix for a lower checkpoint goes into that branch (`but amend -t <branch> <ids>`); GitButler restacks the branches above it.
3. **Rerun `npm run gate`** for every checkpoint you changed.
4. **Write it down once.** If the feedback applies beyond this PR, add `docs/engineering/lessons/<area>-<slug>.md` ([format](../../../docs/engineering/lessons/README.md)) in the same checkpoint.
5. **Re-request review:**
   1. Run `but push <top-branch>`.
   2. Reply to each comment with what changed, or a reasoned rebuttal. The person who raised a blocking finding decides on the rebuttal, and a maintainer settles any disagreement.
   3. Re-request review with `gh pr edit <n> --add-reviewer <login>`.
