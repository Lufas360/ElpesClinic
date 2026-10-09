---
id: L-ui-beveled-focus
area: ui
applies_to: ["src/**"]
source: "PR #17 review · 9 October 2026"
---

**Rule:** Apply bevel clipping to decorative content rather than the focusable
element, or draw the focus indicator within the clipped shape. Verify the
result by navigating to the action with the keyboard in a browser.

**Why:** An external focus outline is clipped when `clip-path` covers the entire
link or button, leaving keyboard users without a visible focus indicator.
