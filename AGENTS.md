# AGENTS.md

Instructions for every coding agent working in this repository (Claude Code, Codex, Cursor, Copilot or any other). The full human guide is [docs/engineering/workflow.md](docs/engineering/workflow.md).

## Project

Elpes Clinic: a responsive staff dashboard (Google Calendar, a unified WhatsApp, Instagram and Facebook inbox, a lead journey board and contacts) plus a campaign landing page.

- **Scope:** [specs/overview.md](specs/overview.md).
- **Design contract:** [design.md](design.md), [docs/design/](docs/design).
- **Visual reference:** the static preview in [frontend-preview/](frontend-preview). Run it with `python3 -m http.server 4173 --bind 127.0.0.1 --directory frontend-preview`; its routes are `#dashboard`, `#agenda`, `#mensagens`, `#jornada`, `#contactos` and `#campanhas`.
- **App code:** the React + TypeScript web app in `src/` (TEE-40) and the Django backend in `backend/` (TEE-43). Start everything with `./dev.sh`.
- **Backend rules:** the stack is fixed by [ADR 0001](docs/engineering/adr/0001-backend-stack.md) and the schema by [data-model.md](docs/engineering/data-model.md). Build features with [backend-guide.md](docs/engineering/backend-guide.md); don't add frameworks, libraries or layers it doesn't name.
- **Task tracking:** Linear (`TEE-<n>`).

## How work flows

For every Linear issue:

1. **Plan.** Propose ordered checkpoints (a few words each) and get the human's approval before writing code. Use the `plan-checkpoints` skill.
2. **Build one checkpoint at a time** with the `build-checkpoint` skill:
   1. Write tests first.
   2. Run `npm run gate`. It must pass.
   3. For UI changes, compare the result with the reference on desktop and mobile.
   4. Commit on the checkpoint's stacked branch.

   AI reviews (`review-gates` skill) are optional: run them when the human asks.
3. **Publish** the stack as draft PRs and mark them ready when the human says so.
4. **Address feedback** from the codeowner and maintainer: fix, rerun `npm run gate`, record lessons.
5. **Maintainers only** (`maintainer-review` skill): run the authoritative review and merge.

Skills are plain Markdown at `.agents/skills/<name>/SKILL.md`. If your agent doesn't load skills automatically, read the one for the step you're on before acting.

## Hard rules

- **Never skip `npm run gate`** or weaken a test to make it pass. If you believe the gate is wrong, say so in the PR and let a human decide. Never report a check as passed that didn't pass.
- **Read the rules before building or reviewing:** [docs/engineering/review-rules.md](docs/engineering/review-rules.md) and [docs/engineering/lessons/](docs/engineering/lessons).
- **Keep checkpoints small.** One checkpoint = one branch = one PR. Tests go in the same branch as the behavior they prove. No unrelated changes.
- **Use fictional data only.** Never write real names, phone numbers, emails, messages or patient information into code, fixtures, screenshots or PR text. No secrets in the repository.
- **Never merge.** Don't run `gh pr merge`, `but land`, or push to `main`; only maintainers merge. Never merge a PR into another PR's branch.
- **Stay in scope.** No AI, billing, clinical records or Newsoft integration unless Linear approves it.

## Conventions

- **Branch:** `tee-<n>/<k>-<slug>`, for example `tee-40/1-app-shell`.
- **Commit and PR title:** `type(scope): summary (TEE-<n>)`. Types are `feat`, `fix`, `refactor`, `test`, `docs`, `chore` and `ci`.
- **Feature spec:** `specs/features/TEE-<n>-<slug>.md` from [the template](specs/features/_template.md), added in checkpoint 1.
- **Local artifacts** (screenshots, review JSON) go in `.gates/<branch-with-slashes-as-dashes>/`, for example `.gates/tee-40-2-sidebar-nav/`. The directory is gitignored.
- **Language:** code, docs and commit messages are in English. User-facing UI copy is in Portuguese (pt-PT).

## Commands

| Purpose | Command |
| --- | --- |
| Run the app | `./dev.sh` (Postgres in Docker, API, task worker and web app) |
| Gate | `npm run gate`: web typecheck, lint, tests and build, then backend ruff, Django checks, migration drift, pytest and API contract drift |
| API contract | `npm run api:schema` generates `backend/openapi.json` and `src/api/schema.d.ts` (gitignored, never committed) |
| Reference preview | `python3 -m http.server 4173 --bind 127.0.0.1 --directory frontend-preview` |
| Workflow script tests | `npm run test:scripts` (part of `npm run gate`) |

## Version control: GitButler

- Use GitButler (`but`) for every version-control write: branching, committing, amending, pushing and PRs. Read-only `git` (`log`, `diff`, `show`, `blame`) is fine. For exact syntax, read the vendored skill at `.agents/skills/gitbutler/`. That skill is generic: ignore its `but land` and direct-push recipes, and where it disagrees with `but <command> --help`, trust `--help`.
- Assume other people and agents are working in this repository. Only touch branches and commits from your own task.
- **Stack each checkpoint** on the previous one: `but branch new tee-<n>/<k>-<slug> --above <previous-checkpoint-branch>`, then `but commit -b <that-branch> -m "…"`.
- **Small follow-up fixes** belong in the checkpoint commit they fix: use `but absorb` or `but amend`, not new fixup commits.
- **Don't push or open PRs** unless the human asks. When publishing, run `but pr new <top-branch> --draft -t` to create the whole stack. Never use `gh pr create`, because it breaks stack bases.
- **Update from `main`** with `but pull`. After a stack below yours merges, run `but pull` to drop the merged branches.
