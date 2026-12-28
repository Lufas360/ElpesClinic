# TEE-57 Message follow-up source

## References

Roadmap R10; TEE-23/25; existing Message, Appointment and Journey FollowUp contracts.
Parent checkpoint: tee-58/2-messaging-follow-up-boundary.

## Acceptance criteria

- An internal atomic command creates a Journey task for a linked message already associated with
  a visible appointment: inbound CHANGE_REQUEST/CANCEL_REQUEST, or confirmed outbound FAILED.
- Store one Messaging-owned source association per message, including appointment and reason
  as captured at creation, pointing to one existing Journey task. Do not duplicate generic tasks.
- Current linked contact must match the appointment. Use the existing Agenda actor-access rule.
  Missing/inactive actors or owners, unavailable contacts, naive deadlines and invalid sources fail.
- Reprocessing the same source with the same appointment/reason/owner/deadline returns the same
  task without new audit/rows, including concurrent callers. Changed intent conflicts rather than
  silently rewriting the first task. A later manual task state change is not undone by a retry.
- Task titles are generic, not copies of message content. Task/source/audits either all persist or
  all roll back. No message classification, appointment, assignment or journey-stage edits.
- Source association records historical intent; later classification/provider reconciliation is
  not an instruction to rewrite that task. Creating another task from conflicting intent must
  return a conflict for explicit staff resolution, never duplicate or silently replace it.

## Test cases

Repeated inbound requests and failed outbound sources; confirmed/pending/unknown messages rejected;
invalid links/contact mismatch; private appointment access; inactive actor/owner; failure rollback;
changed deadline/owner/reason conflict; real five-worker PostgreSQL race creates one task/source.

## Checkpoint

1. tee-57/10-message-follow-up-source (logic): relation, migration, command and tests.

## Remaining work

This command is a prerequisite, not the finished appointment-response UI or notification caller.
No new HTTP endpoint, automatic calendar change, general task editing/completion or live Meta proof.
Existing message classifications remain editable and the source captures its own immutable context.
