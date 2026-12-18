# TEE-25: Safe notification follow-ups

Linear: https://linear.app/elpesclinic/issue/TEE-25 · Status: approved roadmap

## References

- [Appointment confirmations](TEE-22-appointment-confirmations.md), checkpoints26–29.
- [Reply handling](TEE-57-atomic-appointment-replies.md): existing generic Journey tasks
  and Messaging source context. No second task system.
- [Data model](../../docs/engineering/data-model.md), RF-07 and R12 roadmap.

## Acceptance criteria

Failed confirmed notification delivery must become visible assigned work, with
current booking checks and idempotent source linkage. Unknown delivery must stay
distinct from failure and must never trigger a blind resend.

User decisions, 14 December 2026:

- Follow-up due at min(first detected failure + one hour, appointment start).
  An already past start yields an immediately overdue task, never a later deadline.
- Provide a general in-app signal to staff and a specific in-app signal to the
  active conversation owner; fallback to the active send requester, then active
  booking creator. Without an eligible owner, preserve a visible recoverable issue.
- These are application signals, not external email/WhatsApp notifications.

## Checkpoints

30. System follow-up authorship (logic; prerequisite only).
31. Durable notification source and automatic failure routing (logic).
32. General and specific Messaging signal API and typed client (logic).
33. Existing Mensagens UI signals and real database/browser acceptance (UI).

## Checkpoint30: system follow-up authorship

Necessary cross-module change: Journey FollowUp currently requires a staff creator.
Automatic Messaging work must not impersonate a conversation owner/requester as
the actor who performed a user action. Make only FollowUp.created_by nullable
(new migration, no existing-row rewrite), and add trusted internal
`journey.services.create_system_follow_up` with no actor parameter. It creates
the existing OPEN task and audit with NULL creator/actor, reusing the existing
contact/title/due/owner/waiting-on validation and transaction.

Staff `create_follow_up` continues to require a currently active actor; NULL or
an inactive stale actor is forbidden. Staff HTTP creation continues to derive
authorship exclusively from the session; no system mode or actor override is
exposed. Both paths require an explicit currently active owner and available
contact, timezone-aware due date and bounded nonempty title. Audit failure rolls
back task creation. No journey stage, booking, owner or unrelated behavior changes.

The migration preserves all historical staff authors. Reversing it after system
tasks exist requires retaining/exporting those rows or an explicit human migration
decision; never backfill a fictional staff author merely to restore NOT NULL.

| Given | Action | Observable result |
| --- | --- | --- |
| Available contact and active owner | Internal system creation | OPEN task, NULL creator and audit actor, stable owner/source contact |
| Invalid title/time/waiting-on | System creation | Validation error; no task/audit |
| Missing/inactive owner or unavailable contact | System creation | Explicit refusal; no task |
| Audit persistence fails | System creation | Whole creation rolls back |
| NULL/inactive staff actor | Staff service | Permission denied |
| Staff submits forged system/creator fields | Existing POST | Authenticated staff remains creator |

## Out of scope for checkpoint30

No automatic notification hook, source model, recipient selection, deduplication,
deadline scheduler, failure endpoint, signal UI or generic Journey task completion.
Those use this prerequisite in subsequent checkpoints. No live Meta proof claimed.

## Checkpoint31: durable failure follow-ups

Messaging owns `NotificationFollowUp`: one protected source per NotificationJob,
one optional Journey task, a stored due_at and a safe operational error_code.
created_at records the first durable detection of FAILED; due_at is the earlier
of that instant + one hour and the current appointment start. Failure transitions
atomically create the source and enqueue existing DB work, including no-message
refusals (missing destination/template). Replays do not move the failure clock.
SENDING/UNKNOWN/SENT/CANCELLED/SUPERSEDED do not create failure work. Unknown never
resends. Already tracked failure work is historical and not silently removed if
a late delivery result changes the job.

Internal `ensure_notification_follow_up(job_id)` is the idempotent worker/recovery
boundary, not a send endpoint. Only shared clinic bookings qualify. Choose an
active owner from the associated conversation, then requested_by, then booking
created_by. Use the job's bound valid Message, explicit identity, or only an
unambiguous linked WhatsApp conversation; ambiguous conversations never choose a
random owner. Assignment is a snapshot at task creation, not a reservation of the
conversation. Preserve subsequent explicit task reassignment and completion.

Create the existing system-authored task with fixed safe text; no provider call.
No active owner or unavailable contact leaves source.task NULL with a fixed
recoverable code for subsequent staff signals/recheck. Unexpected persistence
failure rolls back task/audit and is reported by the DB task runner; the already
durable source remains available for recovery. At recovery, clamp an uncreated
task's deadline to an earlier current appointment start; never extend its stored
deadline or move it after a past appointment.

Serialize creation under contact -> appointment -> job -> source locks. Manual
source/classification writes take Contact before Message/Identity; notification
preparation/dispatch take Contact before Appointment/Job/Conversation/Identity.
Use NO KEY UPDATE for the initial Contact lock so identity linking's foreign-key
key-share check does not create an Identity/Contact lock cycle. Notification
Appointment locks also allow FK key-share checks while serializing invalidation.
Preliminary owner routing uses NO KEY UPDATE on User: it must permit identity-link
FK checks before Journey upgrades Contact and then revalidates/locks the owner.
Do not lock Message in the automatic path. Reuse an existing manual task, or let a subsequent
matching manual request adopt the automatic task. Different manual owner/deadline
remains a conflict. Both sources may point to the same generic task; no second
task is created by racing staff and worker requests. Preserve manual authorship.

Tests: definite rejection/no-destination/no-template; queued worker boundary;
all nonfailure exclusions; recipient fallback/inactive/no-owner recovery;
one-hour/start/past/delayed deadline; unavailable contact; audit/queue rollback;
manual-first/automatic-first matching and conflict; PostgreSQL five-worker and
mixed staff/worker races. Source records do not rewrite any booking or Message.
Regression coverage includes the three-party old-manual/old-worker/new-dispatch
interleaving; recoveries persist earlier deadline clamps even when routing refuses.
Identity-link/requester recovery also covers deferred FK checks and lock upgrades.
Only Messaging model/migration/services/tasks/tests and schema/spec docs change.
General/personal HTTP reads and UI signals are checkpoint32, not yet delivered.

## Checkpoint32: staff attention API and typed client

GET `/api/v1/messaging/attention` returns a shared paginated list plus team_count
and mine_count. Query scope TEAM (default) or MINE, page/page_size. Counts always
cover all eligible records, not only the selected page/scope. MINE is derived from
the authenticated active staff ID and the durable task's current active owner;
never accept a client-supplied owner to redefine it. Uncreated/unowned work and
UNKNOWN outcomes appear in TEAM only, even when a historical task exists. Closed
tasks leave the failure-work list; unresolved UNKNOWN remains independently visible
to the team. Historical OPEN failure tasks remain if delivery later becomes confirmed.

Only shared clinic appointments qualify. Exclude anonymized/merged contacts from
both rows and counts; private bookings return404 on recheck. Archived contacts
with existing work remain visible. List UNKNOWN jobs separately from confirmed
failures, without creating tasks or resending. Include FAILED jobs with no source
yet, or sources with NULL/OPEN tasks. Reads have no writes or provider calls.

Rows contain job/appointment IDs, contact display name, appointment start, actual
job state, optional task ID/state/owner/owner-active/deadline, mine, can_recheck,
and a fixed allowlisted reason. Do not return message bodies, phone numbers,
credentials, raw error detail or untrusted provider error codes. Use joined reads
with a bounded query count and deterministic due-date/UUID ordering.

POST `/api/v1/notification-jobs/{job_id}/follow-up` accepts an empty object only.
It rechecks shared/privacy scope under Contact/Appointment/Job locks, then invokes
the existing idempotent internal follow-up boundary. A matched existing task is
preserved. Missing active ownership stays a visible pending refusal, never success
claiming a created task. UNKNOWN/no eligible failure work returns400, private,
hidden-contact or unknown IDs404; signed-out staff401. Record a staff recheck audit
without changing the system task's creator or accepting owner/deadline overrides.
It is a task-recovery command, never a provider send/retry endpoint.

Typed client uses session-ID/scope/page-specific cache keys, bounded10-second
refresh and focus refresh, no automatic retries or optimistic success. Disable
reads until staff identity is known. Recheck invalidates all attention pages and
existing follow-up reads, without retrying a failed mutation automatically.
Generated OpenAPI/types remain ignored; no model/migration/global query changes.

Tests cover shared versus personal counts/reads, session owner scope, pending and
unknown cases, completed and late-delivery outcomes, inactive owners, unavailable
contacts, deterministic pagination, privacy/authorization, malformed query/body,
repeat recheck and no provider calls, plus cache segregation/error/invalidation.

## Checkpoint33: existing Mensagens UI signals

Add a compact inline framed section above the existing inbox, only on Mensagens.
Reuse existing tokens, fonts, beveled actions and responsive layout; no navigation,
other-page or inbox redesign. Display team/personal counts and a TEAM/MINE scope
selector, with ten rows per page using the existing pagination pattern. Each row
identifies the contact, booking time in Lisbon, fixed safe explanation, actual
task state/owner availability and deadline. UNKNOWN stays a team-level unresolved
outcome, never a successful delivery or an invitation to resend.

Session confirmation must succeed before loading attention. Hide cached personal
details/counts when session or attention refresh fails; show a fixed retry state,
not a false zero. Read-only empty/loading/error states are explicit. Scope/session
changes do not reuse old rows; reset page on scope change, key content by session.
Polling/focus refresh uses32's typed hooks and does not change inbox drafts/dialogs.
Use a Messaging-specific session query that revalidates on mount/focus and every
ten seconds, independent of the shell's cached profile. Hide content and disable
attention reads while that confirmation is unresolved/fails. Preserve scope/page
and a running recovery guard while rechecking the same session; reset on staff-ID
change. Tests seed both profile/session/attention caches before expiry or staff change.
Paused/offline checks are unresolved too. Each completed check supplies a fresh
client-side confirmation token, included in attention cache keys. In this UI,
session checks drive periodic/focus/reconnect refresh; attention has no independent
refresh that could race them. Validate the token and idle successful session state
both before and after each attention request, including mutation invalidation.
Test real focus refresh with a deferred session response, offline cache re-entry,
and simultaneous session/attention invalidation.

For can_recheck rows, `Verificar tarefa` uses only the32 recovery mutation.
Disable repeat actions and scope/page changes while it is pending. A lost/error
response preserves the row and permits explicit safe recheck; no optimistic task
or raw provider error detail. Updated task presence comes from the refreshed API.
Resolve explanation/state codes through Map with a safe fallback, render names
as text and tolerate unknown date/code values without crashing.

Automated tests: authenticated/session failure; counts and scopes; empty list;
pagination/reset; pending duplicate click; recovery/error; refresh hides cached
counts/details; untrusted codes/names; route integration. Manual isolated DB/browser
proof at1440x900 and390x844, including reload, keyboard focus, general/personal
scope and task recovery. G2 compares the existing preview and pre-change app for
tokens/layout; this approved additive operational section has no old equivalent.

## Checkpoint35a: reminder consent foundation

Reuse Contact ConsentRecord with a distinct REMINDERS purpose; the append-only
existing staff consent serializer and services accept it. Messaging reads the latest
reminder and MESSAGING decisions through existing selectors; either refusal blocks
reminders without changing replies or confirmations. An unknown contact fails closed.
When latest decisions share a timestamp, any refusal at that timestamp takes precedence;
their relative append order is not reliable. A later unambiguous grant restores consent.
No scheduling or delivery is enabled by this foundation. Add only the model choice,
its migration, a Messaging read boundary and tests; no new consent table or UI.
The tie-aware read lives in the existing Contacts selectors layer.

## Checkpoint35b / branch36: shared reminder dispatch

Allow existing notification preparation and dispatch for REMINDER_24H only, in
addition to CONFIRMATION. Reuse locks, current appointment checks, identity, durable
claim, retries, outcome reconciliation and task routing. Choose a uniquely designated
mock template by notification kind, render reminder history accurately, and enforce
both reminder-specific and general message consent at admission. REMINDER_48H remains
unsupported. Test stale/cancelled/future/opt-out/missing template, rejected and
unknown results, and five concurrent workers against PostgreSQL. This is mock-only;
creating reminder jobs, schedule review, periodic dispatch and live approval remain
separate. No new endpoint, table or provider implementation.

Reminder dispatch in this checkpoint refuses live mode before provider admission.
This checkpoint's live-mode restriction is superseded by TEE-19 checkpoint44's
explicit, account-scoped live allowlist; unconfigured live mode still fails closed.
Contacts.record_consent takes the existing Contact NO KEY UPDATE lock for MESSAGING
and REMINDERS decisions, serializing the append and audit with notification admission
through its durable claim. An already claimed provider call cannot be recalled.
This narrow Contacts service change prevents a consent refusal from committing between
reminder consent check and claim; test both purposes with PostgreSQL transactions.

## Checkpoint43: worker failure acceptance

Exercise a due reminder through the actual database worker with a simulated provider
rejection or ambiguous timeout. A rejection must create one assigned follow-up and a
team attention signal; an unknown outcome stays visible without a failure task or
automatic retry. Repeated queued work must never call the provider a second time.
