# TEE-13: Session appointment form

Linear: https://linear.app/sumcap/issue/TEE-13 · Owner: Gonçalo · Status: approved

## References

- UI: `frontend-preview/#agenda`, [design.md](../../design.md), [overlays](../../docs/design/overlays.md).
- Behavior: CAL-03; this synthetic frontend slice does not complete linked Google/CRM booking.
- Author approved both checkpoints in batch on 11 October 2026, above the existing calendar stack.

## Acceptance criteria

- Agenda is headed Calendários and has the reference Nova consulta action.
- A named native dialog contains labeled name, date, time and service fields, Cancel, close and save actions. Below 768px it becomes the approved bottom sheet. Keyboard focus enters the form and returns to the trigger on dismissal; Escape and backdrop dismiss.
- Initial fields use the fixed demonstration date 2026-09-24 and 15:00, with evaluation/follow-up services. Checkpoint 1 displays the form with save disabled until checkpoint 2 supplies saving.
- Valid submissions add exactly one confirmed synthetic appointment in memory, announce local success, close the form, and show its month. Existing search remains active, with feedback if it hides the new card.
- Records persist across route navigation during this app session; reload resets them. The synthetic UI slices in checkpoints 1 and 2 introduce no provider calls or appointment persistence.
- For a linked staff account booking a clinic appointment through the backend, the Google event description identifies the connected account as `Marcada por: <email>`. An unlinked staff account does not acquire another user's identity, and changing the appointment keeps the original description.
- Name is trimmed, required and limited to 80 characters. Date and minute-resolution time are validated. Local Europe/Lisbon input becomes a UTC instant independently of browser timezone. Nonexistent or ambiguous daylight-saving times are rejected with an actionable inline error instead of silently choosing an instant.
- Fields and errors remain usable with keyboard, in both themes, and at 390px without page overflow.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Agenda | Nova consulta is activated | Calendários heading and named form with reference defaults and two services | 1 |
| 2 | Open form | Cancel, close, Escape or backdrop is used | Form closes and focus returns to Nova consulta | 1 |
| 3 | Open form on mobile or by keyboard | Fields/actions are traversed | Bottom sheet scrolls; focus stays inside, is visible, and background is inert | 1 |
| 4 | Valid synthetic name/date/time/service | Save is submitted | One confirmed card appears in the chosen month, local success is announced and form closes | 2 |
| 5 | Blank/whitespace name or invalid date/time | Save is attempted | No card is added; field-linked error appears | 2 |
| 6 | Lisbon summer/winter times, browser in another zone | Save is attempted | Correct Lisbon display and UTC stored instant | 2 |
| 7 | Lisbon DST gap or repeated hour | Save is attempted | Inline error asks for a different time; no card is added | 2 |
| 8 | A new card and active search | Routes change, query clears, or app reloads | Query filtering works; routes preserve card; reload restores fixtures | 2 |
| 9 | Previously canceled form | Form reopens | Defaults are fresh; discarded values do not create appointments | 2 |
| 10 | Staff member with a connected personal Google account | Clinic appointment is created | Clinic Google event description identifies that account | 3 |
| 11 | Staff member without a connected personal Google account | Clinic appointment is created | No other staff member's email is placed in the event | 3 |
| 12 | Attributed clinic appointment | Appointment time changes | Event keeps its original attribution | 3 |

## Checkpoints

1. `tee-13/1-appointment-form` — heading, action and accessible form shell (UI), above `tee-12/4-theme-toggle`.
2. `tee-13/2-session-booking` — validated Lisbon-time booking and session calendar state (UI).
3. `tee-13/3-booker-email` — connected booker attribution in the clinic Google event (backend).

## Out of scope and open questions

- The first two checkpoints are synthetic UI slices. Checkpoint 3 adds attribution to the existing backend booking flow; contact linking, availability/conflict rules, rescheduling, cancellation and attendance behavior remain owned by their existing backend work.
- Existing appointment detail panel remains deferred. Removed page demonstration sentence and shared footer stay removed. The form keeps short, honest session-only wording.
- Linear plan comment was previously rejected by automatic approval review; the approved plan is recorded locally.
