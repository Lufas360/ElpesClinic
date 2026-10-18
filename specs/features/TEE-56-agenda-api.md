# TEE-56: Agenda API integration

## References

- Behavior: user-approved request in this task; `src/api/schema.d.ts`; `docs/engineering/review-rules.md`.
- UI: `frontend-preview/#agenda`, `design.md`, and `docs/design/overlays.md`.
- Backend contract: `GET` and `POST /api/v1/appointments`; generated `Appointment` and `BookRequest` schemas.

## Acceptance criteria

- [ ] Agenda requests appointments for the selected calendar month using the generated OpenAPI client and React Query.
- [ ] Changing month changes the appointment query key and date range.
- [ ] Loading and API failures are visible and controlled; an empty successful response uses the empty-list state.
- [ ] Appointment rows show API contact, start date/time and state in Europe/Lisbon.
- [ ] Booking uses selected contact and calendar IDs, explicit start/end instants and an idempotency key typed from OpenAPI.
- [ ] Duplicate submission is prevented while pending; API errors remain visible and do not close the dialog.
- [ ] Successful creation closes the dialog and invalidates all appointment list queries.

## Test cases

| Given | When | Then | Checkpoint |
| --- | --- | --- | --- |
| Agenda is opened | Appointment request is pending | A loading status is shown | 1 |
| September 2026 is selected | Agenda query completes with a booking | The month bounds are sent and its Lisbon date/time/contact/state appear | 1 |
| Agenda query returns an error | The result is rendered | A controlled error is shown instead of an empty table | 1 |
| October is selected | Month navigation is used | A new query is made with October bounds | 1 |
| Booking form has valid contact, calendar, date and time | Save succeeds | A typed POST is sent, modal closes and appointment list is invalidated | 2 |
| Booking POST fails | Save is attempted | The error is shown and the dialog stays open | 2 |
| Booking POST is pending | Save is attempted again | The submit button is disabled | 2 |

## Checkpoints

1. `tee-56/1-agenda-query-states` — month query, typed appointment rows and loading/error/empty states (logic).
2. `tee-56/2-book-appointment` — reference selectors, idempotent creation mutation and cache invalidation (logic).

## Persistence recovery authorized in chat

The user explicitly requested persistent bookings after restarting `./dev`. The agenda now reads
PostgreSQL through `selectors.agenda`, and `services.book_appointment` saves an appointment, its
history and audit before requesting the configured calendar provider. The development provider is
still a fake; this does not implement live Google Calendar.

The form preserves its name entry flow: `contact_name` explicitly creates a new contact inside the
idempotent booking action, without merging people by name. API clients may instead supply a contact
UUID. Exactly one is required. Calendars/services are selected from the API, and Lisbon wall times
become UTC instants. Missing or ambiguous DST times are rejected.

Request identities are retained across reloads using only a SHA-256 booking fingerprint and UUID
in browser storage; booking contents are not stored there. Provider timeouts retain a pending row.
A same-key retry reconciles through the provider's request-key lookup without another create call.
Absent confirmation, the pending booking remains visible with an explicit synchronization state.
Saved appointments are loaded from PostgreSQL after process/browser restart, independently of the
fake provider's in-memory events. A successful booking navigates to its calendar month.

Regression coverage includes persistence after provider reset and browser component remount,
same-key duplicate suppression, changed-key payload conflicts, lost-response recovery, permissions,
inactive calendars, inline contact creation and no name-based merge, error value retention, pending
submission, month navigation and Lisbon DST conversion.

## Booking permission and calendar-selector correction

User requested fixing booking's permission error and removing the calendar selector. The Vite
proxy now preserves the browser Host instead of replacing it with the API target host, allowing
Django's normal Origin/CSRF checks to validate same-origin browser requests without trusting
foreign origins or disabling CSRF. The form automatically uses the unique calendar named Clínica
(accent-insensitive) or the sole active calendar. Ambiguous configurations remain blocked with
an explicit error rather than silently selecting an unrelated calendar. No calendar selector or
placeholder is shown. Database booking persistence and request identities remain unchanged.
