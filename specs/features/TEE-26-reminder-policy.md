# TEE-26: Single reminder policy

Linear: https://linear.app/elpesclinic/issue/TEE-26 · Status: approved plan

## Scope and decisions

One reminder at the previous day's identical Europe/Lisbon wall time, stored in UTC.
Booking success time is the eligibility reference, supplied as an aware instant by the
caller. At exactly 24 elapsed hours or less, confirmation only. A reminder whose
calculated target is already reached at booking success is excluded, never caught up.
Nonexistent or ambiguous Lisbon target returns REVIEW with no instant; later checkpoint
must persist a visible staff signal and never send automatically. No 48-hour reminder.
Pure calculation only in checkpoint34: no job creation, consent changes or sending.

## Checkpoints

34. Policy and edge cases (logic).
35. Shared reminder dispatch and consent (logic).
36. Durable planning, scheduling and invalidation (logic).
37. Staff signal and integrated proof (UI).

## Checkpoint34 test cases

- Normal appointment: previous local day at same wall time, UTC returned.
- Exactly24h and less: excluded; >24h with future target: scheduled.
- DST spring nonexistent or autumn repeated target: review without instant.
- DST shift with valid target: correct previous-day Lisbon time and UTC conversion.
- Already reached target: excluded; naive datetimes rejected.
- Policy has no database, clock or provider side effects; no send is enabled here.

Integration, distinct reminder consent and durable review signal are subsequent work.

## Checkpoint37: durable planning boundary

Implement an explicit internal reminder planning boundary with a required aware
booking-success timestamp. Serialize on the existing Appointment lock and reuse
NotificationJob uniqueness and the delayed DB task. Same-version replay preserves
the original due time and terminal/in-flight outcomes. Supersede only older scheduled
reminders. Exclusion creates no job. REVIEW raises an explicit domain error and
creates no job; it is not wired to booking until durable staff review is implemented.
No scheduling hooks change in this checkpoint. Tests cover planning, exclusion,
reschedule version replacement, ambiguous target and five concurrent planners.

## Checkpoint38: durable schedule review

For an ambiguous/nonexistent target, persist a REMINDER_24H job in FAILED state
with reminder_schedule_review and no message or provider call. Its due_at is the
detection instant, never a guessed send time. Reuse existing NotificationFollowUp,
worker and owner fallback; task title says to review the reminder time. Replay keeps
one job/source/task; API and Messaging render a safe specific explanation, never
claim a failed delivery. Explicit booking hooks remain a later checkpoint.

The safe explanation preserves both schedule review and unavailable owner/contact
conditions, including inactive existing task owner. Due time, queued task processing
and absence of provider calls are verified; no booking-hook behavior changes here.

## Checkpoint39: connect booking hooks

Reuse the existing Scheduling-to-Messaging confirmation hook: after eligible
confirmed/synced booking/export or tracked update, plan a reminder using the current
success instant; repeat calls reuse the existing versioned job. Shared tracked
sync may replace work; untracked imports, private/past/cancelled or pending bookings
do not start it. Existing cancellation/reschedule supersedes scheduled work. Keep
confirmation behavior and tests, scope filters by kind as needed. Test booking, replay,
24-hour boundary, reschedule, cancellation and existing calendar paths. No new UI.

## Checkpoint40: stale schedule review

If a schedule-review job refers to an older appointment version or a non-confirmed
appointment, preserve its historical task/source without silently closing it. Display
an explicit outdated-review explanation, disable recheck, and reject recheck server-side.
A queued worker must not create a new task after the appointment changes. Ordinary
failed deliveries retain their existing handling; hidden/private contacts remain hidden.

## Checkpoint41: worker acceptance regression

Exercise booking, the delayed database worker and simulated provider as one path.
Verify a normal reminder is sent once; cancellation prevents it; rescheduling
suppresses the old job and sends only the replacement at its new due time; and
withdrawing reminder consent before dispatch prevents a send. Re-running the worker
must not create another message or provider call. This is offline proof only.
