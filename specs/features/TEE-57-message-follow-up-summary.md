# TEE-57 — Persisted message follow-up summary

## Checkpoint 13

Display the server-provided appointment reply and follow-up task inside the existing
Messaging history bubble. This checkpoint is read-only; the handling form follows
separately. No Calendar or Journey screen changes.

## Acceptance

- Messages without classification or task retain their existing bubble content.
- Classified messages show a Portuguese reply label.
- Persisted tasks show open/completed/cancelled state, deadline in Europe/Lisbon,
  and ownership relative to the signed-in member, without displaying raw UUIDs.
- The task's captured origin remains visible when the current classification has
  subsequently changed. A confirmation does not imply that an older task was closed.
- Legacy change/cancellation classifications without a task explicitly need follow-up.
- Missing signed-in identity uses a neutral owner label; another owner is never
  presented as the current member. Delivery-failure tasks also have a reason label.
- React renders content as text, using existing design tokens and wrapping at 390px.

## Visual scope

The preview has no task metadata. The intentional addition is a compact metadata
group within its existing message bubble, using the existing fine separator,
typography, token colors and mobile wrapping. Reference and app screenshots must
compare this shell; fixture wording and task metadata are explicit differences.

## Verification

Tests cover persisted states, a corrected reply with historical source, Lisbon time,
missing tasks and owner labels. Run the full gate, capture desktop/mobile state,
then G2 and two independent G3 reviews before proceeding.
