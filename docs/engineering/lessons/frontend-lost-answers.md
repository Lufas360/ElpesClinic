---
id: L-frontend-lost-answers
area: frontend
applies_to: ["src/**", "backend/apps/**"]
source: "TEE-58 checkpoint 5 G3 · 25 December 2026"
---

**Rule:** After a create whose answer was lost, the form sends only the very same request, with the
same id, until it succeeds. Only a refusal that names a wrong value frees it, because the API looks
for a repeat before any check that can change, so nothing was saved then. The API tells a repeat by
what was asked the first time, never by how the record is now or by who asks.

**Why:** Staff who saw the session end, or an option retired, while they confirmed a contact got an
empty form for a contact that existed. A colleague's correction made the true repeat a conflict and
another request a success, and a colleague who signed in to confirm it got a conflict every time.
