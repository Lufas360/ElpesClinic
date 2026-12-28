---
name: maintainer-review
description: Maintainer-only. Review a published PR stack in this repo. Check CI and codeowner approval, read the diff (with two independent AI reviewers if the maintainer wants them), consolidate the findings for the maintainer to decide on, post the GitHub reviews, and print the bottom-up merge commands. Use when a maintainer asks to review, approve or land a PR or stack.
---

# Maintainer review

This is the last step before `main`. The maintainer decides; you prepare the evidence. **Don't post anything to GitHub until the maintainer confirms, and never merge.** Merging is a human keystroke: print the commands for the maintainer to type with `!`.

Work in `.gates/review/<pr-number>/`. Read [review-rules.md](../../../docs/engineering/review-rules.md) and [lessons/](../../../docs/engineering/lessons) first.

## 1. Map the stack

Run `gh pr list --state open --json number,title,headRefName,baseRefName,isDraft,author,headRefOid`. Starting from the given PR or branch, follow `baseRefName` down to `main` and follow the PRs whose base is this head upward. Review the stack bottom-up.

## 2. Check preconditions for each PR

| Check | How | If it fails |
| --- | --- | --- |
| Ready, not draft | `isDraft` | Skip the PR |
| CI green | `gh pr checks <n>`: `G1 behavior` | Ask the author to fix it |
| A codeowner approved each owned area (an approval on an earlier commit counts; your own review covers what changed since) | `node scripts/ci/codeowners.mjs --pr <n>` | Wait for the codeowner |

Show the maintainer the table. A PR that fails a precondition doesn't get reviewed yet, and neither do the PRs stacked above it, unless the maintainer says otherwise.

## 3. Review the diff

1. `git fetch origin`.
2. Save each PR's own diff: `git diff origin/<base>...origin/<head> > .gates/review/<n>/diff.patch`.
3. Review each diff against the rules and the spec. If the maintainer asks for it, also run the two reviewers from [review-gates](../review-gates/SKILL.md) **in parallel** with fresh context:
   - **A:** a Claude subagent on the strongest available model.
   - **B:** `codex exec -s read-only --output-schema .agents/skills/review-gates/references/findings.schema.json -o .gates/review/<n>/g3-B.json "<prompt>"`
   - Include findings from earlier maintainer reviews on the PR as prior findings.
4. **UI PRs:** if you can run the PR's app, compare one or two key states with the reference.

## 4. Consolidate, then let the maintainer decide

For each PR, present:
- **The proposed verdict:** `APPROVE` if there are no blockers, otherwise `REQUEST_CHANGES`.
- **A findings table:** ID, severity, rule, `path:line`, problem, fix, and who reported it.
  - Merge duplicates.
  - Downgrade blockers that cite no rule to notes, except `R-CORRECT` findings that include a failure scenario.
  - Judge the author's rebuttals.

The maintainer can drop, edit or add findings. Wait for their explicit go-ahead.

## 5. Post the review (after confirmation)

Post the review to `gh api repos/{owner}/{repo}/pulls/<n>/reviews -X POST` with a JSON body built from the confirmed findings:
- `commit_id`: the reviewed `headRefOid`.
- `event`: `APPROVE`, `REQUEST_CHANGES` or `COMMENT`.
- `body`: the verdict and the notes.
- `comments[]`: one per blocker, with `path`, `line`, `side: "RIGHT"`, and a `body` that starts with the rule ID. The line must appear in the PR's diff, or GitHub rejects the whole review with a 422. Put findings on other lines in `body`.

GitHub refuses approval of your own PR. If the maintainer wrote the PR, post a `COMMENT`. Another maintainer from the `MAINTAINERS` variable must approve it.

For recurring findings, suggest a lesson file or a rule change to the maintainer.

## 6. Merge commands (printed, not run)

Print commands only for the bottom-most consecutive PRs whose **maintainer approval is on the current head**, starting from the PR whose base is `main`:

```
! gh pr merge <n1> --merge --match-head-commit <approved-sha-1>
! gh pr merge <n2> --merge --match-head-commit <approved-sha-2>
```

- **Order:** the maintainer runs them in order, in one sitting. After each merge, GitHub deletes the branch and retargets the next PR to `main`. Confirm with `gh pr view <next> --json baseRefName` before the next command.
- **Stop** at the first PR that isn't approved on its current head.
- **Head moved after approval:** compare `git diff <old-base>...<old-head> | git patch-id --stable` with the same for the new head. If they're equal (a pure rebase), offer to re-approve without a new review. Otherwise review the change (`git range-diff`) and go back to step 3.
- **Afterwards:** tell the authors to run `but pull`.
