---
id: L-messaging-timestamp-order
area: messaging
applies_to: ["backend/apps/messaging/**"]
source: "TEE-53 handoff review of PR #79"
---

**Rule:** When provider timestamps tie, use local creation time before the UUID
fallback consistently for message history and inbox previews. Tests that verify
unchanged records should compare by identity rather than assume unordered SQL
results follow fixture insertion order.

**Why:** Random UUID order could select an older same-second message as the
preview, and an unordered preservation assertion could fail without any mutation.
