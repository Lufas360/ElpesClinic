# TEE-22: Appointment booking confirmations

Linear: https://linear.app/elpesclinic/issue/TEE-22

Scope: approved Messaging roadmap R9. The user authorized only necessary missing
cross-module portions. Rechecked TEE-22/25/26 on14December2026: confirmations
must use current booking details, prevent duplicate/ambiguous retries and retain
the reply in the inbox. Fake-provider evidence cannot close live acceptance.

## Execution checkpoints

1. **26 — Durable attempt states (logic).** Extend existing NotificationJob.state
   with SENDING and UNKNOWN, preserving its fields/uniqueness/worker/read selectors.
   A persisted in-flight/unknown job retains its source/message and is excluded
   from the scheduled-due queue. This is schema preparation, not a dispatcher.
2. **System send authority (logic).** Add an internal messaging notification
   boundary that reuses durable Message/template attempts, without claiming or
   stealing staff conversation ownership. System authorship is explicit; public
   staff replies keep their existing ownership checks.
3. **Current-version dispatch (logic).** Implement the narrow existing scheduling
   hook as a delegate to messaging orchestration. Lock appointment before job,
   admit only current eligible booking/version/consent, bind one durable attempt,
   release transactions before provider I/O, and reconcile honest outcomes.
4. **Confirmation creation (logic).** Queue one confirmation when a shared booking
   becomes confirmed/synced with no pending provider change. Reuse job uniqueness,
   select an explicit linked eligible identity or fail visibly on missing/ambiguous
   destinations; never infer or silently link a contact from a number.
5. **Failure/recovery acceptance (logic and existing inbox).** Recover interrupted
   attempts without blind resend; preserve early/late delivery events, create
   exactly one assigned follow-up for a confirmed failure, and verify PostgreSQL
   worker races and inbox/API/database evidence. Reuse the existing task boundary.

The detailed send/identity/template admission rules will be fixed in the relevant
checkpoint before its implementation. R12 extends stale-safe dispatch; R13 alone
adds the agreed single previous-day Lisbon reminder. No48-hour/catch-up reminder.

## Checkpoint26: schema and integration boundary

### Cross-module change and reason

`NotificationJob` belongs to the existing scheduling app but is the shared durable
record for Messaging confirmations/reminders. Its current SCHEDULED/SENT/FAILED
choices cannot honestly represent a call in progress or an unresolved outcome.
Only two state choices, one new migration, relevant tests and the data-model
documentation change here. No calendar behavior, scheduling hooks, API, worker,
existing migration, constraints or other module changes.

- SENDING: a durable attempt has been admitted; this does not assert delivery.
- UNKNOWN: the attempt may have reached the provider; reconciliation is required.
- Both remain outside the selector for due SCHEDULED work, retaining the exact
  message, appointment version and attempt metadata across database reload.
- Migration changes choices only; no row is reset to SCHEDULED or rewritten.
  Reversing this choice migration also leaves existing values unchanged. Before
  running older code against such rows, reconcile them or verify that code leaves
  them untouched; a downgrade must never reinterpret them as retry authorization.

### Test cases

| Given | Action | Observable result |
| --- | --- | --- |
| A due job linked to an in-flight message | Validate/save/reload as SENDING | State and source persist; due selector does not return it |
| A due job linked to an ambiguous message | Validate/save/reload as UNKNOWN | Ambiguity and source persist; due selector does not return it |
| An independent due SCHEDULED job | Read due work alongside each unresolved kind | Only the scheduled job is returned |

Schema preparation does not imply any automatic confirmation or reminder is sent.
G2 is N/A because no UI files change. G1 and two independent G3 reviews required.

## Checkpoint27: system-owned notification preparation

Add only an internal `messaging.services.prepare_notification_message` command.
It accepts an existing job UUID, explicitly selected linked identity UUID, and
configured template name/language. It creates no job and makes no provider call.
The next dispatch checkpoint must recheck eligibility and claim before sending.

Lock appointment, then job, then conversation and identity in the existing staff
send lock order. Accept only a due SCHEDULED CONFIRMATION for the current version
of a future shared, active-calendar, CONFIRMED/SYNCED appointment with no pending
change. Refuse unavailable contacts, inactive/non-WhatsApp destinations, unlinked
or mismatched contact identities, archived conversations and messaging opt-outs.
No implicit identity/contact association or change of staff assignment.

Generate the two template parameters from current appointment start in Lisbon:
`DD/MM/YYYY`, `HH:MM`. Require the existing account-scoped simulated catalog to
approve the supplied name/language and two parameters. No default approval.
Retain an honest readable confirmation body and encrypted template parameters.

Persist one PENDING Message with request key equal to the existing job UUID,
appointment FK and `sent_by=NULL` (system authorship), then bind job.message and
the explicit identity. Keep job SCHEDULED until actual dispatch admission. The
same immutable preparation returns the same row. Conflicting identity/template/
language/payload or an unrelated request-key collision fails without replacing
the row. Normal staff send/replay authority is unchanged; a staff request cannot
take ownership of a system attempt. Any refusal rolls back new records/bindings.

Tests prove repeat preparation, current Lisbon parameters, preserved assignment,
system authorship, forbidden staff replay, conflicting input/key, eligibility,
consent and catalog failures. This logic checkpoint has no UI/API/worker hook.

## Checkpoint28: dispatch and outcome reconciliation

Implement the existing scheduling dispatch hook as a thin delegate to Messaging.
No booking creation hook yet. Admit a due current confirmation under appointment
then job locks, using checkpoint27 preparation and the existing Message claim.
Move job to SENDING and increment attempts only for a successful claim; commit
before provider I/O. System sends preserve the staff conversation owner.

An explicit job identity takes precedence; otherwise require exactly one linked
active WhatsApp identity for the booking contact. Missing/ambiguous destinations
fail visibly by stable job error code. Select exactly one configured simulated
template for that account with `notification_kind="CONFIRMATION"`; still require
the existing explicit simulated approval/language/two-parameter validation. Empty,
ambiguous or live-mode mock approval fails closed, with no network call.

Obsolete/cancelled/past bookings become SUPERSEDED. An unresolved booking sync or
pending change stays scheduled without dispatch. Messaging opt-out is CANCELLED.
Reminder kinds remain disabled here, including the legacy48-hour kind.

Persist SENT only from SENT/DELIVERED/READ Message outcomes; FAILED from a definite
failure; UNKNOWN after possible dispatch or an interrupted admitted call. Never
resend UNKNOWN or an in-flight call. A proven pre-dispatch failure may retry the
same bound message/key after one minute, at most three admitted attempts, with
current booking/destination/consent/catalog checked again. Renewing this internal
job authority must not change public staff retry ownership checks.

Use the existing database task runner for delayed recovery and safe retry.
Provider status callbacks queue non-sending job reconciliation after Message
changes, including early correlation and read watermarks. Reconciliation never
calls a provider and never changes a newer job/version. Confirmed delivery-failure
follow-up creation and notification creation hooks remain subsequent work; this
checkpoint does not claim their acceptance criteria complete.

## Checkpoint29: automatic confirmation creation

Add internal `queue_booking_confirmation(appointment_id, requested_by,
only_if_tracked=False)`. Under the appointment lock, create/reuse one current-version
confirmation job for a future active shared CONFIRMED/SYNCED booking with no pending
change. Store the real requesting staff reference; never call Meta in booking code.
Queue existing database work atomically with the job, including re-evaluation of
an existing SCHEDULED job. Task delivery is at least once; job/message claims dedupe
the actual send. Terminal/in-flight/unknown same-version jobs are never reset.

Only SCHEDULED older-version jobs may be superseded. Preserve in-flight/unknown
outcomes and never change another version's message. No job is created for a
private, cancelled/past, unsynced or pending-change appointment.

Necessary scheduling hooks (all call the single Messaging boundary):

- Successful explicit dashboard booking and its durable replay: create/reuse the
  confirmation in the same success transaction.
- Successful reschedule or recovery of an already tracked booking: queue its new
  version; cancellation remains non-eligible. If a change is refused before a
  provider write and booking eligibility is restored, re-evaluate scheduled work.
- Shared Google synchronization: replace work only if that appointment already
  has confirmation tracking; never start messaging previously untracked imports.
- Explicit export of a selected clinic record to Google: queue only after successful
  sync; its replay is idempotent. No personal-calendar or bulk-import hook.

Tests cover atomic booking success/failure/recovery, repeat calls, five concurrent
creation workers, current-version replacement, cancellation, pending/private
exclusion, tracked shared sync and explicit export. These hooks change only the
notification boundary, not calendar CRUD, permissions, history, UI or provider I/O.
The existing scheduling change test must read the real automatically created job
instead of inserting a duplicate fixture; its calendar/history assertions remain.
