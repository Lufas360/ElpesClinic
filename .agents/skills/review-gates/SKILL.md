---
name: review-gates
description: Optional. Reviewer protocols for the G2 UI review (reference vs implementation screenshots) and the G3 adversarial code review, including how to launch two independent, context-isolated reviewers and the JSON findings format. Use when running or acting as a G2 or G3 reviewer for a checkpoint or PR in this repo.
---

# Review gates (optional)

These reviews aren't required to merge. Run them when the human asks, or suggest them for risky changes such as authentication, personal data and money.

A review only works if the reviewer is independent. Each reviewer starts with **fresh context**. It sees only the inputs listed here, never the implementer's reasoning, chat history or the other reviewer's output. Reviewers write JSON that matches [findings.schema.json](references/findings.schema.json).

| Gate | Protocol | Inputs | Verdicts |
| --- | --- | --- | --- |
| G2 UI | [references/ui-review.md](references/ui-review.md) | Screenshot pairs, checkpoint scope, `design.md`, `docs/design/` | `PASS`, `CHANGES`, `INVALID` |
| G3 Code | [references/code-review.md](references/code-review.md) | `diff.patch`, spec, `review-rules.md`, `lessons/` | `APPROVE`, `CHANGES` |

On later rounds, give each reviewer only its **own** previous findings plus the implementer's rebuttals. It confirms fixes and rules on each rebuttal.

## Launching two independent G3 reviewers

Use two reviewers from **different model families** where possible. Run them in parallel. Name the outputs `.gates/<dir>/g3-A-r<round>.json` and `g3-B-r<round>.json`.

The prompt is the same for both reviewers (fill in the paths):

```
You are Reviewer <A|B> for gate G3 in the Elpes Clinic repo. Follow
.agents/skills/review-gates/references/code-review.md exactly.
Diff: .gates/<dir>/diff.patch  Spec: <spec path or "PR body">  Round: <r>
Prior findings and rebuttals: <path or "none">
Write only JSON matching .agents/skills/review-gates/references/findings.schema.json
to .gates/<dir>/g3-<A|B>-r<r>.json.
```

How to launch each reviewer:
- **Claude subagent:** start a new subagent with only the prompt above.
- **Codex CLI:** `codex exec -s read-only --output-schema .agents/skills/review-gates/references/findings.schema.json -o .gates/<dir>/g3-B-r<r>.json "<prompt>"`. Codex writes the JSON through `-o`, so replace the prompt's last sentence with "Reply only with the JSON."
- **Claude CLI:** `claude -p "<prompt>" --allowedTools "Read,Grep,Glob,Write"`
- **Any other agent:** open a new session or chat with no history and give it the prompt.

G2 works the same way, with a single vision-capable reviewer using [ui-review.md](references/ui-review.md) and writing to `.gates/<dir>/g2-r<round>.json`.

## Reading the results

- The gate passes only when every reviewer's verdict is `APPROVE` (G3) or `PASS` (G2) and there are no blockers left.
- **A blocker must cite a rule ID** (`R-…` from review-rules.md or `L-…` from lessons/). A blocker without an ID counts as a note. An `R-CORRECT` blocker also needs a concrete failure scenario.
- **Every note is fixed or rebutted** in one line.
- **An implementer can't dismiss a blocker.** The only ways past one are a fix, or a rebuttal that the reviewer accepts in the next round. If they still disagree after that, a maintainer decides.
