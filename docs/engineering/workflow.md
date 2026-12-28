# Checkpoints and review

How code for Elpes Clinic is planned, tested, reviewed and merged. Owner: Luis H. · Linear [TEE-5](https://linear.app/sumcap/issue/TEE-5) (DEL-01).

We split work into small checkpoints. Each PR needs two things to merge: a passing `npm run gate` in CI and the maintainer's review.

The workflow is the same whichever coding agent you use. Agents start from [AGENTS.md](../../AGENTS.md), and the step-by-step instructions live in [`.agents/skills/`](../../.agents/skills).

## Roles

| Role | Who | Responsibility |
| --- | --- | --- |
| Author | Owner of the Linear issue, working with any agent | Plans checkpoints, runs the inner loop, publishes the stack, addresses feedback |
| Codeowner | Owner of the touched paths in [`.github/CODEOWNERS`](../../.github/CODEOWNERS) | First human review: domain correctness, spec fit and meaningful tests |
| Maintainer | Luis (tech lead), João and António, listed in the `MAINTAINERS` repo variable | Final review and approval, merging |

## The loop

1. Plan the checkpoints; the author approves them.
2. For each checkpoint: tests first, implement, `npm run gate`, commit on its stacked branch.
3. Publish the stack: draft, then ready.
4. A codeowner or the maintainer reviews. Fix what they ask for.
5. The maintainer merges, bottom-up.

## 1. Checkpoints

A checkpoint is a small, ordered slice of an issue. It should take a reviewer minutes, not hours; aim for 400 or fewer changed lines (lockfiles, snapshots and vendored files don't count). The first checkpoint is usually a skeleton. Later checkpoints add complexity only after the earlier ones have passed review.

- **Plan first.** The agent proposes the sequence with a few words per checkpoint, and the author approves it before any code is written. One decision is easier to review than ten pages of spec. Use the `plan-checkpoints` skill.
- **Spec in checkpoint 1.** Features with more than one checkpoint add `specs/features/TEE-<n>-<slug>.md` from the [template](../../specs/features/_template.md) in their first checkpoint. It holds the references, the acceptance criteria, user-perspective test cases and the checkpoint list. For a single-checkpoint change, the PR body is enough.
- **The reference is the spec.** For UI, the reference is [`frontend-preview/`](../../frontend-preview), [design.md](../../design.md) and [docs/design/](../design). For behavior, it's the spec file plus the Linear acceptance criteria. Agents read the relevant part of the reference directly; they don't rely on a summary of it.
- **One checkpoint = one GitButler branch = one PR.** Branches stack in dependency order. Tests go in the same branch as the behavior they prove.

| Thing | Convention | Example |
| --- | --- | --- |
| Branch | `tee-<n>/<k>-<slug>` | `tee-40/1-app-shell` |
| Commit and PR title | `type(scope): summary (TEE-<n>)` | `feat(web): add app shell and sidebar (TEE-40)` |
| Types | `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `ci` | |

## 2. The gate

`npm run gate` at the repository root runs typecheck, lint, tests, the production build and the backend checks. The author runs it before publishing, and the `G1 behavior` CI job repeats it on every ready PR. Fix a failure; never weaken a test or report a failed check as passed.

For UI changes, compare the result with the [reference](../../frontend-preview) on desktop (1440×900) and mobile (390×844), with fictional data.

AI reviews are optional. The `review-gates` skill has the protocols for a UI comparison and for two independent code reviews. Use them for risky changes such as authentication, personal data and money.

## 3. Publish and review

1. **Publish:** `but pr new <top-branch> --draft -t` creates PRs for the whole stack, bottom-up. Fill each body from the [PR template](../../.github/pull_request_template.md), then mark the PRs ready with `but pr set-ready <branch>`. For UI changes, add screenshots to the description.
2. **CI** (on ready PRs):
   - `codeowners` requests review from the owners of the changed paths.
   - `G1 behavior` runs `npm run gate`.
3. **Codeowner** checks that the behavior matches the spec, the domain logic is right, and the tests prove something.
4. **Maintainer** reviews each PR and approves it or requests changes. The `maintainer-review` skill helps.
5. **Feedback:** the author's agent fixes each problem in the checkpoint it belongs to, reruns `npm run gate`, pushes with `but push <top-branch>`, and asks for review again. Feedback that generalizes becomes a lesson (§5).

## 4. Merge

- **Only maintainers merge.** Never merge a PR into another PR's branch, push to `main`, or use `but land`. The vendored GitButler skill describes `but land` for general use, but it doesn't apply here.
- **Bottom-up, with merge commits, in one sitting:** `gh pr merge <n> --merge --match-head-commit <approved-sha>`. GitHub deletes the merged branch and retargets the next PR to `main`. Commit SHAs survive, so nothing needs restacking between merges.
- **An approval covers only the commit it was given on.** If the head moved, the maintainer reviews the change. A pure rebase (same patch) is re-approved without a new review.
- **Afterwards,** authors run `but pull` to drop the merged branches and restack the rest.
- **Maintainer-authored PRs** need another maintainer's approval.

## 5. Memory: lessons

Review feedback should only need giving once. When a finding from a human or an AI reviewer applies beyond the current PR, the author adds a lesson file in the same PR: `docs/engineering/lessons/<area>-<slug>.md` ([format](lessons/README.md)). There is one file per lesson, so parallel stacks never conflict.

Every implementer and reviewer reads `review-rules.md` and `lessons/` before working, so later checkpoints need less steering. Maintainers promote stable lessons into `review-rules.md` and delete wrong ones.

## 6. Autonomy

| Mode | Human involvement | Allowed |
| --- | --- | --- |
| Supervised | The author approves each checkpoint before the next starts | Default |
| Batch | The agent builds up to 3 checkpoints in a row; the author reviews them together | Any author, per issue |
| Unattended | The agent runs for hours or overnight | Not yet: only once CI runs G1 for real |

`npm run gate` must pass in every mode.

## 7. Status definitions

| Status | Meaning | Set by |
| --- | --- | --- |
| In review | PR stack is ready (not draft) | Author |
| Approved | Maintainer approval on the current head | Maintainer |
| Merged | On `main` | Maintainer |
| Deployed | Running on staging (after OPS-02) | Platform |
| Validated | Accepted by QA or the client against the acceptance criteria | QA / delivery |
| Released | In production for the clinic | Delivery |

Merged doesn't mean done: a Linear issue closes only at the state its acceptance criteria require. Enable the Linear GitHub integration so that PR events move issues automatically. A branch or title containing `TEE-<n>` links the PR to the issue.

## 8. What enforces what

The repository is private on GitHub Free, so branch protection is unavailable and most controls are soft. The table shows where each control lives.

| Control | Mechanism | Strength |
| --- | --- | --- |
| No raw git writes, `gh pr create`, `gh pr merge` or `but land` from Claude Code | [`.claude/hooks/guard-vcs.mjs`](../../.claude/hooks/guard-vcs.mjs) | Guardrail (Claude Code only). Catches common command forms; not a security boundary |
| Merge commits only; merged branches deleted | Repository settings | Hard |
| G1 behavior | CI `G1` job | Soft |
| Codeowner review | CI requests it; maintainer verifies | Soft |
| Final approval, merge | Maintainer, locally | Human-controlled |
| Merges without maintainer approval, direct pushes to `main` | `merge-audit` workflow comments on the PR and adds a label, or opens an issue | Audit |

Upgrading to GitHub Pro would allow a ruleset on `main` with required checks and approvals, which would make the soft rows hard.

## 9. Day-1 setup

1. Install the [GitButler CLI](https://docs.gitbutler.com/cli-overview) and the [GitHub CLI](https://cli.github.com), then `gh auth login`.
2. Clone the repo. Run `but setup`, `but config forge auth` and `but pr template .github/pull_request_template.md` in it.
3. Set up your agent:
   - **Claude Code** reads `CLAUDE.md` (which imports `AGENTS.md`), the skills in `.claude/skills` and the hooks in `.claude/settings.json`.
   - **Codex, Copilot and OpenCode** read `AGENTS.md` and `.agents/skills/`.
   - **Any other agent:** point it at `AGENTS.md`. Each skill is plain Markdown in `.agents/skills/<name>/SKILL.md`, so tell the agent to read the one for the step it's on.
   - **Windows:** `.claude/skills` is a symlink. Enable Developer Mode and `core.symlinks=true` before cloning.
4. Connect your GitHub account in Linear.
5. Optional: RTK (Rust Token Killer; ask Luis for his `RTK.md`) reduces agent token use on CLI output. It's personal tooling and not required.

## 10. Not yet in place

- `CODEOWNERS` area lines, to be added as the app, backend and database directories appear.
- A ruleset on `main`, if soft controls prove insufficient (needs GitHub Pro).
