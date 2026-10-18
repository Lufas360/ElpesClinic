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

## Known backend dependency

The scheduling API contract exists, but `selectors.agenda` and `services.book_appointment` still raise `NotImplementedError("TEE-56")`. Until the backend checkpoint lands, these frontend calls will receive controlled API errors rather than live appointments or successful bookings.
