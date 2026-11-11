---
name: plan-checkpoints
description: Break a Linear issue (TEE-<n>) into small, ordered checkpoints and a feature spec, and get the human's approval before any code is written. Use when starting work on an issue in this repo, or when asked to plan, scope, slice or break down a feature.
---

# Plan checkpoints

The goal is one decision the human can make in a minute or two, not ten pages to skim. Don't write implementation code in this skill.

## Steps

1. **Read the issue.** Use the Linear tool if you have one; otherwise ask the human to paste the description and acceptance criteria. Also read [specs/overview.md](../../../specs/overview.md), [review-rules.md](../../../docs/engineering/review-rules.md) and every file in [lessons/](../../../docs/engineering/lessons).
2. **Read the reference directly**, only the part this issue touches:
   - **UI:** the matching `frontend-preview/` route and the relevant sections of `design.md` and `docs/design/`.
   - **Behavior:** the decision records and specs named in the issue, plus the existing code.

   Don't summarize the reference into a long spec. The reference *is* the spec.
3. **Propose checkpoints:**
   - Order them so each builds on the previous one, and size each for a few minutes of review (400 or fewer changed lines).
   - Make the first checkpoint a skeleton (routes, layout, types, empty states). Add one small section at a time, and start complex behavior only after the foundation exists.
   - Label each one `UI` or `logic`. Logic checkpoints skip G2.
   - Describe each in **a few words**:

   ```
   TEE-40 · React app shell · 4 checkpoints · mode: supervised
   1. tee-40/1-app-skeleton    Vite + TS app, `npm run gate`       logic
   2. tee-40/2-sidebar-nav     sidebar + mobile bottom nav         UI
   3. tee-40/3-page-switcher   six routes, empty pages             UI
   4. tee-40/4-shots-harness   `npm run shots` for G2              logic
   Open questions: <only what blocks the plan>
   ```
4. **Ask for approval and stop.** The human may reorder, split, merge or drop checkpoints. Also ask which autonomy mode to use: *supervised* (the default; human sign-off after every checkpoint) or *batch* (up to 3 checkpoints, then sign-off).
5. **Write the spec after approval,** if the plan has more than one checkpoint: `specs/features/TEE-<n>-<slug>.md` from [the template](../../../specs/features/_template.md).
   - **Test cases** describe what the user sees (given / when / then) and map to checkpoints. Cover more than the happy path: empty, error, permission, slow or failed provider, mobile width and keyboard-only cases.
   - **Edge cases:** if your agent can start a fresh-context subagent, have one propose them. Give it only the issue, the reference and the rules.

   The spec file is committed as part of checkpoint 1; `build-checkpoint` does this. For a single-checkpoint change, put the acceptance criteria and test cases in the PR body instead.
6. If you have Linear access, post the approved checkpoint list as a comment on the issue.

Next, run `build-checkpoint` for checkpoint 1.
