---
id: L-messaging-claim-admission
area: messaging
applies_to: ["backend/apps/messaging/**"]
source: "TEE-57 checkpoint24 G3 · 14 December 2026"
---

**Rule:** A dispatch claim must compare-and-swap against the exact durable marker
whose admission was checked. A stale initial-send snapshot must never consume a
later retryable failure. Renew retry authority under the same conversation lock
used by claim/release, and test the interleaving with unchanged and changed owners.

**Why:** An OR-filter accepted either an initial NULL marker or a later
pre-dispatch failure, while only the latter snapshot triggered ownership checks.
A paused initial request could therefore make an unintended second attempt.
