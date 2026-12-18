# TEE-57: Messaging database integration

Linear: https://linear.app/sumcap/issue/TEE-57 · Owner: messaging contributor · Status: approved messaging roadmap

## References

- Architecture: [ADR 0001](../../docs/engineering/adr/0001-backend-stack.md).
- Storage: [data-model.md](../../docs/engineering/data-model.md), messaging section.
- Behavior: existing messaging API/service contracts and RF-12/RF-22.
- Rules: [review-rules.md](../../docs/engineering/review-rules.md).

## Scope

The human authorized the two proposed messaging storage adjustments: an unread revision and an
explicit unknown outbound outcome. Checkpoint 1 prepares their schema, serializers and migration.
Checkpoint 2 makes the persisted inbox and message-history reads operational. Checkpoint 3
makes a staff read acknowledgement safe when an inbound message arrives concurrently; later
checkpoint 4 turns an ambiguous outbound timeout into a terminal-for-retry `UNKNOWN` result;
checkpoint 5 safely reconciles an interrupted claim; checkpoint 6 lets staff classify a received
reply against the linked contact's appointment without changing the agenda; checkpoint 7 replaces
the obsolete Java-facing route notes with one concise Django integration guide.

Only change `backend/apps/messaging/`, the shared unbuilt-contract test, its tests, this spec and
the messaging data-model section. Reuse the existing routes, PostgreSQL, authentication, audit
and provider infrastructure. No changes to accounts, contacts, scheduling, global configuration,
frontend, or legacy Java implementation.

## Acceptance criteria

- [ ] Every conversation has a persisted nonnegative `unread_revision`, initially zero.
- [ ] The conversation response exposes the revision so a later read command can compare it.
- [ ] Outbound message storage and its response contract support `UNKNOWN`, separate from
  `PENDING`, confirmed states and `FAILED`.
- [ ] Inbound messages still only permit `RECEIVED`; existing idempotency constraints remain.
- [ ] A new messaging migration preserves existing rows, unread counts and outbound states.
- [ ] The migration reverses safely by mapping unknown results to `PENDING` with a stable
  ambiguity marker before removing `UNKNOWN` from the choices. Never convert them to `FAILED`.
- [ ] Generated contracts are regenerated for validation, not committed.
- [ ] A send left in `PENDING` with a durable in-flight claim is never resent after an interruption.
- [ ] After a five-minute grace period, reconciliation records that unresolved result as `UNKNOWN`.
- [ ] Staff can classify a received message as a confirmation, change request or cancellation
  request against an appointment belonging to the conversation's linked contact.
- [ ] Classification does not alter an appointment, its history, the calendar or notification jobs;
  it records an auditable message-only change.
- [ ] An unlinked conversation, an outbound message, or an appointment for a different contact is
  rejected without changing the message.
- [ ] Classification uses the same actor-visible appointment boundary as the Agenda. Another
  staff member's private appointment is 404 and creates no classification or audit change, even
  when its contact matches. Shared clinic appointments and the actor's own remain eligible.
- [ ] Relinking an identity is refused when it would leave one of its existing classifications
  pointing at an appointment for a different contact.
- [ ] One current guide identifies Django as the authoritative runtime and lists only the actual
  staff and webhook routes, mock-provider status and live-integration boundary.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | A new conversation | Serialized | Revision zero appears alongside the unread count | 1 |
| 2 | Revision advanced after inbound activity | Serialized | The current revision is exposed | 1 |
| 3 | A negative revision | Validated/persisted | It is rejected | 1 |
| 4 | An ambiguous outbound message | Validated/serialized | State is UNKNOWN, not FAILED or SENT | 1 |
| 5 | An inbound message with UNKNOWN | Persisted | The existing inbound constraint rejects it | 1 |
| 6 | Existing conversation and pending message | Migration applied | Their IDs, unread count and message state survive | 1 |
| 7 | An unknown result | Migration reversed | It remains ambiguous as PENDING with an error marker | 1 |
| 8 | A signed-in staff member | Opens the inbox | It receives persisted conversations in newest-first, deterministic order with safe linked-contact summary | 2 |
| 9 | An inbox filter | Filters by state, provider or unread status | It returns only matching persisted conversations | 2 |
| 10 | A signed-in staff member | Opens a conversation history | It receives only that conversation's persisted messages, newest-first and paginated | 2 |
| 11 | An unknown conversation ID | Opens its history | It receives the shared 404 response rather than an empty, misleading page | 2 |
| 12 | A staff member opens a conversation | Posts the revision returned by the inbox | The unread count clears only while that revision is current | 3 |
| 13 | An inbound message arrives after the inbox was read | Staff posts the old revision | The API returns 409 and preserves the new unread message | 3 |
| 14 | A webhook is replayed | The same inbound message is processed again | The unread count and revision do not increment twice | 3 |
| 15 | A malformed, missing or negative revision | Staff posts to the read endpoint | The API returns 400 without changing the conversation | 3 |
| 16 | An outbound provider timeout | Staff sends a message | It is stored as `UNKNOWN` with an ambiguity reason, without claiming it was sent | 4 |
| 17 | An ambiguous outbound request repeats | Staff repeats the same idempotency key | The existing `UNKNOWN` message returns unchanged and the provider is not called again | 4 |
| 18 | The first outbound request is still calling the provider | The same idempotency key arrives concurrently | It observes the in-flight request and does not make a second provider call | 4 |
| 19 | A process leaves an outbound request claimed and pending for more than five minutes | Reconciliation runs | It becomes `UNKNOWN` with `dispatch_outcome_unknown`; no provider call occurs | 5 |
| 20 | A recent claimed request, an ordinary pending request, or a final result | Reconciliation runs | Its state is unchanged | 5 |
| 21 | A linked inbound message and that contact's appointment | Staff classifies the reply | The message links to the appointment with an audit event; the appointment stays unchanged | 6 |
| 22 | An outbound or unlinked message, or another contact's appointment | Staff classifies the reply | The request is rejected with a stable code and the message stays unchanged | 6 |
| 23 | A classified conversation is relinked, or a relink happens before classification | The second operation runs | No final state links a message classification to an appointment for a different contact | 6 |
| 24 | A contributor reads the current messaging guide | It needs the API or provider status | It finds the Django routes, database behaviour and mock/live boundary without relying on the legacy Java draft | 7 |
| 25 | A linked contact with an appointment on a personal calendar | Staff reads and classifies it | The owner can classify; another staff member gets the same 404 as Agenda, with no message/audit mutation | 8 |

## Checkpoints

1. `tee-57/1-messaging-safety-schema`: unread revision, unknown state, migration and tests (logic).
2. `tee-57/2-persisted-inbox-reads`: PostgreSQL-backed inbox and message-history selectors,
   existing GET routes, filters, deterministic order and tests (logic).
3. `tee-57/3-versioned-mark-read`: require the observed unread revision when marking a
   conversation read; increment it for each new inbound message; compare it transactionally and
   reject a stale acknowledgement without clearing unread messages (logic).
4. `tee-57/4-ambiguous-outbound-outcome`: turn a provider-unavailable result into `UNKNOWN` and
   atomically claim the existing idempotency key before the provider call so it remains
   nonretryable, including while a request is in flight (logic).
5. `tee-57/5-interrupted-dispatch-recovery`: after a grace period, record an interrupted durable
   claim as `UNKNOWN` without calling the provider or resending it (logic).
6. `tee-57/6-appointment-reply-classification`: let staff classify an inbound reply only against
   the linked contact's appointment, audit it, and refuse a relink that would invalidate an
   existing classification (logic).
7. `tee-57/7-messaging-contract-documentation`: publish the current Django integration guide and
   mark the retained Java prototype as non-authoritative (documentation).
8. `tee-57/8-classification-appointment-access`: reuse the existing actor-scoped appointment
   selector when classifying a reply; preserve Agenda access rules (logic).

The remaining versioned read, linking, send and webhook checkpoints are a proposed roadmap.
Review their concrete scopes before implementation. The first two checkpoints deliberately make
the storage contract and read path reliable before staff can mutate message state.

## Out of scope and open questions

- `UNKNOWN` records a timeout without authorizing an automatic or same-key resend.
- Classification does not confirm, reschedule, cancel or otherwise mutate an appointment. Those
  agenda actions remain owned by their separate scheduling contracts.
- A read acknowledgement does not itself increment `unread_revision`: it acknowledges the
  inbound-message generation seen by staff, so retrying the same successful acknowledgement is
  harmless. Only a newly persisted inbound message advances the generation.
- Meta network access, sign-in, contact changes, templates and reminders remain outside scope.
- Full TEE-57 completion still requires reconciling any additional current Linear criteria.

## Checkpoint42: current messaging handoff

Document local startup, reproducible offline reminder verification, current API and
Meta configuration inputs, and the remaining real-connection/template limitations.
Mark older channel notes as historical where later checkpoints supersede their status.
This handoff describes the combined local stack; it does not claim merge or live proof.
