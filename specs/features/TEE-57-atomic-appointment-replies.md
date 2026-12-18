# TEE-57 Atomic staff appointment reply handling

## References

Roadmap R11; MSG-07 / TEE-23; existing classify route, classify_reply and message/task source command.
Parent: tee-57/10-message-follow-up-source. Messaging only; no new endpoint or schema migration.
Necessary shared configuration edit: one enum-name override for FollowUp.State, so the reused
task states have a stable generated API name without schema warnings. No other settings changes.

## Acceptance criteria

- Existing POST messages/{id}/classify records CONFIRMED with no task fields and creates no task.
- CHANGE_REQUEST/CANCEL_REQUEST require explicit follow_up_owner (active staff UUID) and
  follow_up_due_at (timestamp with offset). Missing/invalid values return 400, with no writes.
- The handler records classification and its assigned Journey task in one transaction. Task or
  audit failure rolls back classification, task/source and new audits. Calendar remains unchanged.
- Matching retries reuse the existing task. Changed owner/deadline/reason/appointment intent
  conflicts, rolling back any attempted reclassification instead of duplicating/replacing work.
- Confirmation correction may change the classification; any previously captured task remains
  visible with its original appointment/reason for explicit manual review, never silently closed.
- Response and persisted message history expose nullable follow_up metadata: task UUID, state,
  owner, due_at, captured appointment and reason. History reads do not create tasks; preload the
  relation for bounded history query cost. Existing authentication/Agenda access rules apply.
- Existing low-level classify_reply stays available for classification-only internal use; the
  public endpoint uses the atomic handler. No automatic free-text interpretation or booking edits.

## Test cases

Successful change/cancel -> task and refreshed history; same-input replay; missing/invalid owner or
offset deadline; confirmation with/without forbidden task fields; unknown owner; rollback on task
failure; changed retry 409 without extra audit; preserved historical context on confirmation
correction; nullable metadata on old messages; existing private-appointment/link/auth tests.

## Checkpoint and remaining work

1. tee-57/11-atomic-appointment-replies (logic): API command, projection, tests and guide.

The API input contract now requires task details for change/cancel requests. Existing regression
calls for these requests must supply them; confirmation-only requests remain unchanged.
Frontend controls, task completion/resolution and notification callers remain separate checkpoints.
