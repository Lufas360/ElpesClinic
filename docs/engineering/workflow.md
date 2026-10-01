# Checkpoints & Gates

How code for Elpes Clinic is planned, tested, reviewed and merged. Owner: Luis H. · Linear [TEE-5](https://linear.app/sumcap/issue/TEE-5) (DEL-01).

Adapted from Shopify's [Helix](https://shopify.engineering/helix). We don't expect an agent's first attempt to be right. We split work into checkpoints small enough to review at a glance, and each checkpoint has to pass gates in order before the next one builds on it. **An attempt is allowed to be wrong. It is not allowed to merge until it isn't.**

The workflow is the same whichever coding agent you use. Agents start from [AGENTS.md](../../AGENTS.md), and the step-by-step instructions live in [`.agents/skills/`](../../.agents/skills).

## Roles

| Role | Who | Responsibility |
| --- | --- | --- |
| Author | Owner of the Linear issue, working with any agent | Plans checkpoints, runs the inner loop, publishes the stack, addresses feedback |
| Codeowner | Owner of the touched paths in [`.github/CODEOWNERS`](../../.github/CODEOWNERS) | First human review (G4b): domain correctness, spec fit and meaningful tests |
| Maintainer | Luis (tech lead) plus one delegate, listed in the `MAINTAINERS` repo variable | Authoritative G3 review, final approval (G4c), merging |

## The loop

```mermaid
flowchart TD
  I[Linear issue] --> P[Checkpoint plan<br/>author approves]
  P --> T[Tests first]
  T --> G1[G1 Behavior]
  G1 --> G2[G2 UI review<br/>UI changes only]
  G2 --> G3[G3 Two adversarial reviews]
  G3 --> A[G4a Author sign-off<br/>commit on stacked branch]
  G1 -. fail .-> X[Fix]
  G2 -. fail .-> X
  G3 -. findings .-> X
  X --> G1
  A -->|next checkpoint| T
  A --> R[Publish stack<br/>draft → ready]
  R --> C[G4b Codeowner approval]
  C --> M[G4c Maintainer review]
  M -. changes requested .-> X
  M --> L[Maintainer merges bottom-up]
```

The **inner loop** (tests → G1 → G2 → G3 → sign-off) runs on the author's machine for every checkpoint. The **outer loop** (codeowner → maintainer → merge) runs once per published stack.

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

## 2. Gates

| Gate | Proves | Run by | Passes when | Evidence in PR |
| --- | --- | --- | --- | --- |
| G1 Behavior | It works | Author's agent; CI repeats it | `npm run gate` exits 0 and the checkpoint's test cases pass | `PASS` with command and commit, or `N/A` |
| G2 UI | It matches the reference | Author's agent; maintainer spot-checks | A fresh-context vision reviewer returns PASS | Verdict and state pairs compared; screenshots stay in `.gates/` |
| G3 Adversarial review | The code meets our rules | Two isolated reviewers for the author; the maintainer runs the authoritative pair | Both reviewers APPROVE | Verdicts and rounds per reviewer |
| G4 Human | Scope, judgment and taste | (a) author, (b) codeowner, (c) maintainer | Sign-off, then GitHub approvals | Checkbox and PR reviews |

Rules that make these gates rather than advice:

1. **Order matters.** When a gate fails, fix the problem and run the affected gates again. G1 always reruns. G2 reruns if anything visible changed. G3 then reviews the new code.
2. **Only a gate can pass itself.** An agent may retry as often as it needs to. It may not declare a failed gate "good enough". If a gate itself seems wrong (a flaky test, an incorrect finding), record that in the evidence and a human decides.
3. **Findings are enforceable.** G2 and G3 reviewers check against [review-rules.md](review-rules.md) and [lessons/](lessons). A blocking finding must cite a rule or lesson ID. Every finding is fixed or explicitly rebutted in the evidence. A blocking finding closes when it's fixed, or when the reviewer who raised it accepts the rebuttal; AI reviewers rule on rebuttals in their next round. A maintainer settles any disagreement that remains.
4. **Independent reviewers.** The two G3 reviewers start with fresh context, see only the diff, the spec and the rules, and preferably come from different model families. Neither sees the other's output. On later rounds, each reviewer gets only its own earlier findings and the rebuttals to them.
5. **G2 applies only to UI.** A checkpoint that changes no UI files skips G2 and states "N/A: logic-only".

### G1 contract

`npm run gate` at the repository root runs typecheck, lint, the unit and integration tests, and the production build. It must be fast and use no network. [TEE-40](https://linear.app/sumcap/issue/TEE-40) creates it in its first checkpoint. That checkpoint sets up the test runner first, then writes its failing tests. The `G1 behavior` CI job runs it on every ready PR once `package.json` exists.

G1 is `N/A` only for changes with no executable code: docs, config, templates and schemas. Code without `npm run gate` (for example, these workflow scripts) records the command that tested it instead, such as `node --test …`.

### G2 contract

Screenshots compare the reference and the implementation in **matched states**:

- same screen and data state
- clock frozen at 24 September 2026, Europe/Lisbon
- synthetic fixtures only
- desktop at 1440×900 and mobile at 390×844

The reference preview runs with `python3 -m http.server 4173 --bind 127.0.0.1 --directory frontend-preview`, and its screens are the hash routes `#dashboard`, `#agenda`, `#mensagens`, `#jornada`, `#contactos` and `#campanhas`.

The preview's demo date is already fixed at 24 September 2026. The app needs a fixed-clock hook for captures, which TEE-40 chooses. TEE-40 adds `npm run shots -- <state>`, which captures both apps into `.gates/<gate-dir>/ui/` from a shared state list (name, reference URL, app route and setup steps). Until it exists, capture with Playwright (`--timezone Europe/Lisbon`) or your agent's browser tool under the same rules. The preview's Google Fonts need a network connection. The reviewer compares only what the checkpoint built, lists every difference with a severity and an on-screen location, and returns INVALID if the two screenshots show different states.

## 3. Publish and review

1. **Publish:** `but pr new <top-branch> --draft -t` creates PRs for the whole stack, bottom-up. Fill each body from the [PR template](../../.github/pull_request_template.md) with evidence, then mark the PRs ready with `but pr set-ready <branch>`. Gate artifacts stay on the author's machine in `.gates/`, so for UI checkpoints the author drags the key screenshot pairs into the PR description on GitHub.
2. **CI** (on ready PRs):
   - `pr-policy` checks the title, the Linear ID and the evidence.
   - `codeowners` requests review from the owners of the changed paths.
   - `G1` runs the behavior gate.
3. **Codeowner (G4b)** reviews what the rules can't: the behavior matches the spec, the domain logic is right, and the tests prove something.
4. **Maintainer (G4c)** runs the `maintainer-review` skill once per stack. It checks the preconditions, runs two independent reviewers, and posts one review per PR: approve or request changes.
5. **Feedback:** the author's agent fixes each problem in the checkpoint it belongs to, reruns the gates, updates the evidence, pushes with `but push <top-branch>`, and asks for review again. Feedback that generalizes becomes a lesson (§5).

## 4. Merge

- **Only maintainers merge.** Never merge a PR into another PR's branch, push to `main`, or use `but land`. The vendored GitButler skill describes `but land` for general use, but it doesn't apply here.
- **Bottom-up, with merge commits, in one sitting:** `gh pr merge <n> --merge --match-head-commit <approved-sha>`. GitHub deletes the merged branch and retargets the next PR to `main`. Commit SHAs survive, so nothing needs restacking between merges.
- **An approval covers only the commit it was given on.** If the head moved, the maintainer reviews the change. A pure rebase (same patch) is re-approved without a new review.
- **Afterwards,** authors run `but pull` to drop the merged branches and restack the rest.
- **Maintainer-authored PRs** need the other maintainer's approval once a delegate is named. Until then, the sole maintainer merges their own PR after both AI reviewers approve, and `merge-audit` records it.

## 5. Memory: lessons

Review feedback should only need giving once. When a finding from a human or an AI reviewer applies beyond the current PR, the author adds a lesson file in the same PR: `docs/engineering/lessons/<area>-<slug>.md` ([format](lessons/README.md)). There is one file per lesson, so parallel stacks never conflict.

Every implementer and reviewer reads `review-rules.md` and `lessons/` before working, so later checkpoints need less steering. Maintainers promote stable lessons into `review-rules.md` and delete wrong ones.

## 6. Autonomy

| Mode | Human involvement | Allowed |
| --- | --- | --- |
| Supervised | The author approves each checkpoint before the next starts | Default |
| Batch | The agent builds up to 3 checkpoints in a row; the author reviews them together | Any author, per issue |
| Unattended | The agent runs for hours or overnight | Not yet: only once CI runs G1 for real |

The gates stay the same in every mode.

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

The repository is private on GitHub Free, so branch protection is unavailable and most gates are soft. The table shows where each control lives.

| Control | Mechanism | Strength |
| --- | --- | --- |
| No raw git writes, `gh pr create`, `gh pr merge` or `but land` from Claude Code | [`.claude/hooks/guard-vcs.mjs`](../../.claude/hooks/guard-vcs.mjs) | Guardrail (Claude Code only). Catches common command forms; not a security boundary |
| Merge commits only; merged branches deleted | Repository settings | Hard |
| Title, Linear ID, evidence | `pr-policy` check | Soft (red check) |
| G1 behavior | CI `G1` job | Soft |
| Codeowner review | CI requests it; maintainer verifies | Soft |
| G3 authoritative review, final approval, merge | Maintainer, locally | Human-controlled |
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

- The real G1 command and the `npm run shots` capture tool, which arrive with TEE-40. The `G1 behavior` job already runs `npm run gate`; CI-01 extends it with caching, end-to-end tests and stack-parent checks.
- `CODEOWNERS` area lines, to be added as the app, backend and database directories appear.
- A named delegate maintainer.
- A ruleset on `main`, if soft gates prove insufficient (needs GitHub Pro).
