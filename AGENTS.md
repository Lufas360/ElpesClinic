# AGENTS.md

Instructions for every coding agent working in this repository (Claude Code, Codex, Cursor, Copilot or any other). The full human guide is [docs/engineering/workflow.md](docs/engineering/workflow.md).

## Project

Elpes Clinic: a responsive staff dashboard (Google Calendar, a unified WhatsApp, Instagram and Facebook inbox, a lead journey board and contacts) plus a campaign landing page.

- **Scope:** [specs/overview.md](specs/overview.md).
- **Design contract:** [design.md](design.md), [docs/design/](docs/design).
- **Visual reference:** the static preview in [frontend-preview/](frontend-preview). Run it with `python3 -m http.server 4173 --bind 127.0.0.1 --directory frontend-preview`; its routes are `#dashboard`, `#agenda`, `#mensagens`, `#jornada`, `#contactos` and `#campanhas`.
- **App code:** none yet. React and TypeScript arrive with TEE-40, the backend and database with TEE-39 and TEE-43.
- **Task tracking:** Linear (`TEE-<n>`).

## How work flows: Checkpoints & Gates

A first attempt may be wrong, but it can't merge until it's right. For every Linear issue:

1. **Plan.** Propose ordered checkpoints (a few words each) and get the human's approval before writing code. Use the `plan-checkpoints` skill.
2. **Build one checkpoint at a time** with the `build-checkpoint` skill:
   1. Write tests first.
   2. **G1 Behavior:** `npm run gate`.
   3. **G2 UI review** against the reference (UI changes only).
   4. **G3 Two independent adversarial reviews** against the rules (`review-gates` skill).
   5. Human sign-off. You commit on the checkpoint's stacked branch early (the gates need a diff) and amend fixes into it; sign-off makes the checkpoint final.
3. **Publish** the stack as draft PRs with the evidence filled in, and mark them ready when the human says so.
4. **Address feedback** from the codeowner and maintainer: fix, rerun the gates, record lessons.
5. **Maintainers only** (`maintainer-review` skill): run the authoritative review and merge.

Skills are plain Markdown at `.agents/skills/<name>/SKILL.md`. If your agent doesn't load skills automatically, read the one for the step you're on before acting.

## Hard rules

- **Never waive a gate.** You may retry as often as needed. If you believe a gate is wrong, say so in the PR evidence and let a human decide. Never mark a gate passed that didn't pass.
- **Read the rules before building or reviewing:** [docs/engineering/review-rules.md](docs/engineering/review-rules.md) and [docs/engineering/lessons/](docs/engineering/lessons).
- **Keep checkpoints small.** One checkpoint = one branch = one PR. Tests go in the same branch as the behavior they prove. No unrelated changes.
- **Use fictional data only.** Never write real names, phone numbers, emails, messages or patient information into code, fixtures, screenshots or PR text. No secrets in the repository.
- **Never merge.** Don't run `gh pr merge`, `but land`, or push to `main`; only maintainers merge. Never merge a PR into another PR's branch.
- **Stay in scope.** No AI, billing, clinical records or Newsoft integration unless Linear approves it.

## Conventions

- **Branch:** `tee-<n>/<k>-<slug>`, for example `tee-40/1-app-shell`.
- **Commit and PR title:** `type(scope): summary (TEE-<n>)`. Types are `feat`, `fix`, `refactor`, `test`, `docs`, `chore` and `ci`.
- **Feature spec:** `specs/features/TEE-<n>-<slug>.md` from [the template](specs/features/_template.md), added in checkpoint 1.
- **Gate artifacts** (screenshots, review JSON) go in `.gates/<branch-with-slashes-as-dashes>/`, for example `.gates/tee-40-2-sidebar-nav/`. The directory is gitignored. Summarize the artifacts in the PR's "Gate evidence" section.
- **Language:** code, docs and commit messages are in English. User-facing UI copy is in Portuguese (pt-PT).

## Commands

| Purpose | Command |
| --- | --- |
| G1 behavior gate | `npm run gate`: typecheck, lint, tests and build. TEE-40 adds it; until then G1 is N/A for non-code changes. |
| G2 screenshots | `npm run shots -- <state>` (added by TEE-40; see workflow.md §2 until then) |
| Reference preview | `python3 -m http.server 4173 --bind 127.0.0.1 --directory frontend-preview` |
| Workflow script tests | `node --test "scripts/ci/**/*.test.mjs" ".claude/hooks/*.test.mjs"` |

## Version control: GitButler

- Use GitButler (`but`) for every version-control write: branching, committing, amending, pushing and PRs. Read-only `git` (`log`, `diff`, `show`, `blame`) is fine. For exact syntax, read the vendored skill at `.agents/skills/gitbutler/`. That skill is generic: ignore its `but land` and direct-push recipes, and where it disagrees with `but <command> --help`, trust `--help`.
- Assume other people and agents are working in this repository. Only touch branches and commits from your own task.
- **Stack each checkpoint** on the previous one: `but branch new tee-<n>/<k>-<slug> --above <previous-checkpoint-branch>`, then `but commit -b <that-branch> -m "…"`.
- **Small follow-up fixes** belong in the checkpoint commit they fix: use `but absorb` or `but amend`, not new fixup commits.
- **Don't push or open PRs** unless the human asks. When publishing, run `but pr new <top-branch> --draft -t` to create the whole stack. Never use `gh pr create`, because it breaks stack bases.
- **Update from `main`** with `but pull`. After a stack below yours merges, run `but pull` to drop the merged branches.
