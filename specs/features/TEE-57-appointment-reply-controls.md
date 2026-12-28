# TEE-57 — Explicit appointment reply controls

## Checkpoint 14

Add a Messaging-only staff dialog using existing appointment reads and the atomic
reply command. Inbound messages in a linked conversation can be handled by signed-in
staff. No Calendar or Journey screen changes, no automatic booking edits.

## Acceptance

- Explicitly select a visible appointment belonging to the linked contact. Search a
  Lisbon calendar month, initially the received message's month; empty/error/loading
  results cannot submit. Never list another contact's appointments.
- Choose confirmation, change request or cancellation request. Confirmation creates
  no new task. Requests require explicit assignment to the current member and an
  explicit Lisbon deadline. The existing API validates authorization/contact again.
- Present the current member as the available task owner; do not invent a staff
  directory. Wider owner selection is a separate capability.
- Keep one native dialog, focus on entry, trap focus, restore the trigger after close
  (or the current conversation heading if history polling removed that trigger).
  Dismiss pristine forms; dirty forms require an explicit discard action in the same
  dialog. Pending or ambiguous outcomes cannot be dismissed or edited.
- No double submission or automatic retry. An ambiguous network/5xx outcome freezes
  the exact intent; only explicit retry with identical payload is available. Success
  is shown only after a response. Definitive API refusal is visible and permits edits.
- Lisbon conversion rejects nonexistent/ambiguous deadline wall times. No HTML
  insertion, no local storage of message or appointment data.
- Existing CSS dialog/bottom sheet pattern and tokens, usable at390px.

## Verification

Tests first: real hooks and mocked HTTP cover contact filtering, confirmation,
request payload, pending/ambiguous replay, definitive rejection, failed reads,
deadline validation and dismiss rules. Full G1,G2 and two independent G3 reviews.
Manual proof uses the isolated fictional DB; this is not live Meta proof.

Visual baseline: docs/design/components.md specifies the intentional new task
fields. Compare the preview's existing contact-dialog geometry, field styles and
actions at the same viewport; no appointment-handling demo exists in that preview.
Do not claim these are identical functional workflows.

## Checkpoint20 — Stable dialog lifetime

Keep the appointment reply dialog in the stable inbox owner shared by contact
association dialogs. Sidebar replacement/empty filtered pages and history polling
must not discard a dirty draft, pending write or unknown-result intent. Freeze the
source message, contact, staff member and received timestamp at open; selecting
another row cannot retarget the original write or show its appointments. Preserve
same-input manual retry and explicit dirty discard. Restore the original connected
trigger or the current heading/inbox fallback. Keep exactly one modal. No change to
classification, task/appointment data rules, design, APIs or another module.

Regression coverage: draft/pending/unknown × replaced/empty sidebar, plus detached
history trigger. Existing contact association and appointment dialog suites remain
required. Recheck the existing UI shell and focus at desktop/mobile sizes.
