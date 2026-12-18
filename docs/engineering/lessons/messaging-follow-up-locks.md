---
id: L-messaging-follow-up-locks
area: messaging
applies_to: ["backend/apps/messaging/**"]
source: "TEE-25 checkpoint31 G3 · 14 December 2026"
---

**Rule:** Check the combined lock graph of manual source creation, automatic
follow-ups and notification admission. Take Contact before their Message/Identity
or Appointment/Job locks, and allow FK key-share checks with NO KEY UPDATE where
no referenced key changes. Test the old-message/manual, old-job/worker and
new-version/dispatch interleaving against PostgreSQL.

A preliminary owner-routing lock taken before Journey upgrades Contact must also
allow User FK key-share checks. Cover identity linking by that requester racing
the recovery path, including deferred Contact and linked_by constraint checks.

**Why:** Two individually serialized task paths formed a three-party deadlock
with the dispatcher. Ordinary two-worker deduplication tests did not expose it.
A weaker initial Contact lock alone still allowed a deferred-FK User/Contact
upgrade cycle under the nested generic task service.
