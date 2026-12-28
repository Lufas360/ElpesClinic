---
id: L-messaging-operation-lifetime
area: messaging
applies_to: ["src/messaging/**"]
source: "TEE-18 checkpoint17 and TEE-57 checkpoint20 · 5 December 2026"
---

**Rule:** Keep an active operation's draft, frozen intent and unresolved result in
an owner that outlives polling-driven list/history replacement. A keyed selected
row is not a safe owner. Restore focus to a connected, enabled trigger or the
current heading/inbox. Test pending and ambiguous results through both replacement
and an empty page, not just closing the dialog's own buttons.

**Why:** Sidebar polling could unmount a locked association or appointment-reply
dialog and lose its reconciliation intent without an explicit staff decision.
Closing/unmounting a view does not cancel a server write already in progress.
