# TEE-8: Contact channel identities

Linear: https://linear.app/sumcap/issue/TEE-8 · Owner: Yel (Java draft, PRs #18–#20), rebuilt on the Django foundation · Status: approved

## References

- Behavior: RF-03, RF-04, RF-12, RF-22; [data-model.md](../../docs/engineering/data-model.md) (`ChannelIdentity`, `AuditEvent`).
- Foundation: [ADR 0001](../../docs/engineering/adr/0001-backend-stack.md), [backend-guide.md](../../docs/engineering/backend-guide.md).
- Supersedes the Java draft's spec. One difference by decision: a contact has exactly one journey card (RF-05), so "one contact with several opportunities" no longer applies.

## Acceptance criteria

- [ ] A channel identity is namespaced by channel account (`(channel_account, external_identity_id)`) and is `UNLINKED`, `LINKED` or `NEEDS_REVIEW`; only `LINKED` carries a contact.
- [ ] Contacts are never linked or merged automatically. A new WhatsApp identity whose number matches one or more contacts becomes `NEEDS_REVIEW`; otherwise it stays `UNLINKED`.
- [ ] Signed-in staff can link, relink or unlink an identity. The conversation and its messages stay where they are.
- [ ] Concurrent edits are refused: the write carries the version it read and a stale version gets 409.
- [ ] Every accepted change is audited with actor, identity, prior and new state and contact, time and IP, never message content.
- [ ] Only a `LINKED` identity can be unlinked; anything else is 400 `not_linked`.
- [ ] Staff can list the identities waiting for review (paginated).

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Equal external IDs on two channel accounts | Both identities exist | No collision | 1 |
| 2 | A new WhatsApp identity whose number matches no contact | It is classified | It stays `UNLINKED` | 1 |
| 3 | A new WhatsApp identity whose number matches one or more contacts | It is classified | It becomes `NEEDS_REVIEW`; no contact is attached | 1 |
| 4 | An unlinked or review identity and a contact | Staff link it with the current version | It becomes `LINKED`, version + 1, conversation unchanged | 1 |
| 5 | A linked identity | Staff relink it to another contact, or unlink it | The link changes; history and conversation are untouched | 1 |
| 6 | Two staff members send the same version | The second write arrives | 409 `conflict`; the first link stays | 1 |
| 7 | An anonymized or merged contact | Staff try to link to it | 400 `contact_unavailable`; nothing changes | 1 |
| 8 | An unknown identity or contact ID | Staff link | 404 | 1 |
| 9 | Signed out | A link or unlink is requested | 401, nothing changes | 1 |
| 10 | An accepted link or unlink | It completes | One audit event with actor, identity, prior/new state and contact, IP; no message body | 1 |
| 11 | Identities in several states | Staff open the review list | Only `NEEDS_REVIEW` identities, oldest first | 1 |
| 12 | An `UNLINKED` or `NEEDS_REVIEW` identity | Staff unlink it | 400 `not_linked`; version and audit unchanged | 1 |
| 13 | A relink sent from a stale copy of the identity with the current version | It completes | The audit's prior state is the row actually replaced | 1 |

## Checkpoints

1. `tee-8/1-identity-linking`: classification, link, relink, unlink, review list, audit (logic)

## Out of scope and open questions

- Merging duplicate contacts (RF-04 decisions) stays with `contacts.resolve_duplicate`.
- Linking Instagram and Messenger identities by a matching handle: those providers give no phone number, so they always start `UNLINKED`.
