# TEE-56: Agenda backend integration

Linear: https://linear.app/elpesclinic/issue/TEE-56 · Owners: David and Gonçalo · Status: approved

The user authorized implementation and local commits on 18 October 2026, with final inspection before any push. Proceed autonomously through checkpoints; do not publish.

## References

- UI: `frontend-preview/#agenda`, `design.md`, `docs/design/overlays.md`, existing `tee-56/3-detail-actions` calendar and detail panel.
- Behavior: TEE-11–TEE-16, RF-08–RF-11, ADR 0001, `docs/engineering/data-model.md`.

## Acceptance criteria

- Agenda reads persisted appointments and live external events, using Lisbon dates and stable IDs. Navigation and reload fetch the selected range; loading, empty and error states are honest.
- Booking selects an existing contact, active calendar and service, persists through Django and confirms only when the provider confirms. Reused keys cannot duplicate or change a booking.
- Staff can reschedule and cancel with optimistic version checks, provider etags, visible errors and append-only history. Pending operations cannot be submitted twice.
- Staff records attendance explicitly. Only the first consultation in the scheduled journey stage moves to REALIZADA/FALTOU, in the same transaction.
- Reconciliation imports external changes and cancellations for linked events; external-only events remain read-only and are never stored as CRM appointments. Google RSVP never changes attendance.
- Live Google access is configurable server-side; missing/revoked credentials produce actionable states. Development uses an explicitly labeled fake provider and fictional database records.
- Existing calendar/list layout, search, theme, focus and mobile containment are retained. No demo state mutation is used in the connected agenda.

## Checkpoints

1. `tee-56/4-agenda-reads`: agenda range and booking choices (logic).
2. `tee-56/5-persist-bookings`: idempotent provider-confirmed booking (logic).
3. `tee-56/6-appointment-changes`: reschedule and cancellation (logic).
4. `tee-56/7-attendance-sync`: attendance mapping and reconciliation (logic).
5. `tee-56/8-google-provider`: live Google adapter and connection state (logic).
6. `tee-56/9-colleague-contract`: integrate David’s ef25e55 API metadata, inline-contact booking and request recovery helpers; development provider restart recovery (logic).
7. `tee-56/10-connected-agenda`: typed reads and booking UI (UI).
8. `tee-56/11-connected-actions`: reschedule, cancellation, attendance and contact details (UI).

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Staff and seeded appointments | Read a Lisbon range | Only overlapping appointments and active choices are returned | 1 |
| 2 | Anonymous or invalid range | Read agenda | Shared 401/400 errors, no records | 1 |
| 3 | Active contact/calendar | Book and repeat the request | One Google event, one appointment, one history, confirmed sync | 2 |
| 4 | Changed retry payload, inactive calendar, busy slot, provider failure | Book | No false success or duplicate event | 2 |
| 5 | Synced appointment | Reschedule/cancel | Google and CRM agree, version/history advance, notification jobs invalidated | 3 |
| 6 | Stale version or etag, provider timeout | Change | Explicit error and no silent overwrite; retries reconcile safely | 3 |
| 7 | Ended first consultation in scheduled stage | Record attendance | Matching journey stage and append-only history, atomic update | 4 |
| 8 | Follow-up, terminal or future appointment | Record attendance | No unrelated stage change; invalid transition refused | 4 |
| 9 | Renamed/moved/deleted external event | Sync twice | Stable linkage and no duplicate history; external-only not persisted | 4 |
| 10 | Live credentials missing/revoked, paged Google response, stale etag | Read/write | Safe configuration/error states; conditional idempotent requests | 5 |
| 11 | Staff opens agenda/changes month | Query backend | Correct range, loading/error/empty states; no fixture fallback | 6 |
| 12 | Booking with slow/failed API, invalid Lisbon DST time | Submit | Prevent duplicates, keep form and retry identity, announce only confirmed success | 6 |
| 13 | Selected appointment | Reschedule/cancel/mark attendance | Persisted result after reload; stale conflict prompts refresh | 7 |
| 14 | Mobile 390px or keyboard | Operate agenda and dialogs | Contained horizontal scrolling, visible focus, one modal and focus restored | 6–7 |

## Out of scope and limitations

- No push, PR, merge, reminders, clinical records, or unrelated screen integration.
- Real Google activation requires clinic-owned OAuth credentials and calendar authorization. Never invent account ownership or use real patient data in verification.

## Collaboration update — 19 October 2026

The user authorized pushing the validated stack first, inspecting and integrating David’s commits e8194c0, 5850eee and ef25e55, then continuing. The validated stack through tee-56/7-attendance-sync was pushed; David’s source branch remains unchanged. Port the compatible API contract, browser request identity and CSRF proxy tests; retain the complete monthly view and the reviewed domain writes. Inline names explicitly create new contacts without matching by name. Preserve David’s unique clinic-calendar default without a calendar selector. Further unfinished work remains local for final inspection.

Connected UI intentionally adds a compact provider-state/update row, API loading/error states, and production form copy while retaining the reference geometry/tokens. The production form creates a contact explicitly, selects services from the API, and uses the unique clinic calendar (David’s approved no-calendar-selector behavior). Original demo interaction tests stay isolated in TestApp; the default application route always uses the connected agenda and never falls back to fictional in-memory records on failure.

Connected detail actions reuse the existing panel and shared dialog shell. Production deliberately replaces the demo's editable state/stage shortcuts with versioned Reagendar/Cancelar controls, explicit attendance after the end time, and a read-only contact summary sourced from the CRM. A pending provider operation offers server-held recovery after reload. Reschedule/cancel purposes have no implemented static-preview screen; compare their shell, spacing, buttons and responsive behavior with the reference booking dialog and overlays.md. Operational metadata absent from the backend is shown as not indicated rather than invented.

## Completion checkpoint — existing contacts

`tee-56/12-existing-contact-booking` closes the remaining acceptance gap: when active contacts exist, staff can choose one by its persisted ID or explicitly create a new contact by name. A selected existing contact is never silently matched from typed text and never sends `contact_name`. Switching back to new-contact mode sends only `contact_name`. Provider confirmation and request-key recovery are shared with the existing booking flow.
