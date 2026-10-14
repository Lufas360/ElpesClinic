# TEE-57: Messaging database integration

Linear: https://linear.app/sumcap/issue/TEE-57 · Owner: messaging contributor · Status: approved for the safety-schema checkpoint

## References

- Architecture: [ADR 0001](../../docs/engineering/adr/0001-backend-stack.md).
- Storage: [data-model.md](../../docs/engineering/data-model.md), messaging section.
- Behavior: existing messaging API/service contracts and RF-12/RF-22.
- Rules: [review-rules.md](../../docs/engineering/review-rules.md).

## Scope

The human authorized the two proposed messaging storage adjustments: an unread revision and an
explicit unknown outbound outcome. This checkpoint prepares their schema, serializers and
migration; later service checkpoints enforce read comparisons and dispatch/recovery behavior.
It does not make the currently unbuilt inbox, mark-read or send services operational.

Only change `backend/apps/messaging/`, its tests, this spec and the messaging data-model section.
Reuse the existing PostgreSQL, authentication, audit and provider infrastructure. No changes to
accounts, contacts, scheduling, global configuration, frontend, or legacy Java implementation.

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

## Checkpoints

1. `tee-57/1-messaging-safety-schema`: unread revision, unknown state, migration and tests (logic).

The remaining inbox/history, versioned read, linking, send and webhook checkpoints are a proposed
roadmap. Review their concrete scopes before implementation. This narrowly approved checkpoint
is deliberately first so subsequent read and send services share the same storage contract.

## Out of scope and open questions

- Actual timeout handling, worker claims, reconciliation and no-resend guards are later behavior;
  adding an enum alone does not implement them. PENDING ambiguity markers must remain nonretryable.
- Incrementing revisions and comparing the client's observed revision belong to the later
  inbound/read services; this checkpoint does not claim to have eliminated the runtime race.
- Meta network access, sign-in, contact changes, templates and reminders remain outside scope.
- Full TEE-57 completion still requires reconciling any additional current Linear criteria.
