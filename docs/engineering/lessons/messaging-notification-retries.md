---
id: L-messaging-notification-retries
area: messaging
applies_to: ["backend/apps/messaging/**", "backend/apps/scheduling/**"]
source: "TEE-22 checkpoint28 G3 · 14 December 2026"
---

**Rule:** A bound immutable notification payload does not authorize another send:
recheck the current unique template purpose and approval. Before scheduling a
known pre-dispatch retry, lock appointment then job and reject obsolete versions
or a newer scheduled slot. Preserve an already ambiguous/confirmed in-flight
outcome even if the booking changes afterward.

A new-version creation hook changes only job eligibility. It does not rewrite an
older attempt's message or source snapshot, including a prepared PENDING message.

**Why:** Bound templates skipped changed configuration, while retry bookkeeping
could revive an obsolete job or violate the newer version's scheduled uniqueness.
