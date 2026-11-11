# Lessons

This is the team's review memory. Each lesson records feedback that applies beyond the PR where it was first given. Every implementer and reviewer reads this directory together with [review-rules.md](../review-rules.md) before working. Reviewers cite lessons by their ID, just like rules.

## When to add one

Add a lesson when a reviewer (human or AI) asks for a change and the same mistake could happen elsewhere. Don't add one for a one-off bug. Add it **in the same PR as the fix**, so the rule and the code that follows it land together.

## Format

One file per lesson, so parallel stacks never conflict: `<area>-<slug>.md`, for example `calendar-event-id-is-the-link.md`.

```markdown
---
id: L-calendar-event-id-is-the-link
area: calendar
applies_to: ["src/calendar/**", "server/calendar/**"]
source: "PR #42 · maintainer review · 2026-10-02"
---

**Rule:** Link appointments to Google events by event ID, never by title or start time.

**Why:** Staff rename events and move them. Matching by title created duplicate appointments.
```

Keep the rule to one or two sentences that a reviewer can check against a diff. Maintainers delete lessons that turn out to be wrong, and promote lessons that stay stable into `review-rules.md`.
