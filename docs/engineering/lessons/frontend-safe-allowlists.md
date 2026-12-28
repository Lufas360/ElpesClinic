---
id: L-frontend-safe-allowlists
area: frontend
applies_to: ["src/**"]
source: "TEE-20 checkpoint23 G3 · 5 December 2026"
---

**Rule:** Resolve untrusted string codes through Map or an own-property-only
lookup before rendering allowlisted text. Record typing does not remove inherited
JavaScript properties. Test `__proto__`, `constructor` and an unknown code against
the safe fallback; never render raw provider error detail.

**Why:** An error-code lookup returned an inherited object/function instead of the
generic explanation, crashing React or hiding the intended failure explanation.
