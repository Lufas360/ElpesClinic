# TEE-58 Follow-up boundary for messaging

Approved scope: implement only missing contracts needed by Messaging (3 December 2026).
Linear: https://linear.app/elpesclinic/issue/TEE-58 and its CRM-03 task TEE-10.

## References

- RF-07, RF-20, RF-22; existing FollowUp model and follow-ups API.
- ADR 0001, review rules and existing project audit/permission conventions.

## Acceptance criteria

- Existing signed-in staff POST /api/v1/follow-ups creates one OPEN task with an eligible contact,
  an active persisted owner, aware due date, trimmed nonempty title up to 200 characters and a
  valid waiting-on value. Audit creation atomically, without copying task text to the audit.
- Refuse unavailable contacts (archived, merged or anonymized), missing/inactive owners and
  inactive/missing actors; recheck current persisted availability, not cached model attributes.
- Unknown contacts return 404. Invalid fields return 400, unauthenticated API requests 401.
- Existing GET /api/v1/follow-ups lists open tasks by due date then UUID, including future tasks,
  with optional owner filtering and existing pagination. Exclude anonymized/merged contacts;
  tasks for subsequently archived contacts remain visible for staff follow-up.
- Creation and audit either both persist or neither does. No appointment, stage or card changes.
- No models/migrations, board changes, notes or task-completion implementation in this checkpoint.

## Test cases

Create then list through the API; persisted owner/creator/state and an audit without title text;
invalid title/waiting-on/naive dates; inactive or missing owner; unavailable or unknown contacts;
rollback on audit failure; future and overdue tasks sorted together; owner filters; authentication;
inactive actor; excluded anonymized/merged rows and stable equal-deadline ordering.

## Checkpoint

1. tee-58/2-messaging-follow-up-boundary (logic), parent tee-57/9-backend-test-entrypoint.

## Remaining work

The generic create command is not an idempotency API: separate explicit creates produce separate
tasks. Messaging source-to-task uniqueness and appointment linkage must be added in its own
checkpoint, before claiming repeated delivery/classification processing creates a single task.
No frontend task-list rendering, generic completion command or live provider proof is included.
