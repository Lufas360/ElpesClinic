# TEE-12: Demonstration calendar view

Linear: https://linear.app/sumcap/issue/TEE-12 · Owner: Gonçalo · Status: approved

## References

- UI: `frontend-preview/#agenda`, [design.md](../../design.md), [components](../../docs/design/components.md) §Agenda / Calendários and [overlays](../../docs/design/overlays.md).
- Behavior: CAL-02 acceptance criteria. This approved UI slice does not complete CAL-02 synchronization or day/week views.
- Plan approved on 10 October 2026; supervised mode. The author explicitly requested the first branch name `calendar-view`.

## Acceptance criteria

- [ ] Checkpoint 1 replaces the Agenda placeholder with an empty seven-column monthly calendar, Sunday first, initially September 2026.
- [ ] Complete weeks include subdued adjacent-month days; 24 September 2026 is the fixed demonstration today, marked visually and accessibly.
- [ ] Portuguese headings, full accessible dates, an explicit empty state and the existing demonstration notice communicate the available behavior honestly.
- [ ] At 390px the calendar scrolls inside its own focusable container, without horizontal page overflow; content clears mobile navigation.
- [ ] Checkpoint 2 adds month navigation, Today and appointment cards using fictional records only and explicit Europe/Lisbon display.
- [ ] Checkpoint 3 opens a keyboard-accessible complementary detail panel and restores focus on close.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | The application is open | Agenda is selected or opened directly | Agenda has a named September 2026 calendar and seven Sunday-first columns | 1 |
| 2 | September 2026 is visible | The boundary weeks are read | August 30/31 and October 1–3 surround September; September 1 is Tuesday | 1 |
| 3 | The demonstration is open | Dates are read visually or with a screen reader | Only September 24 has today's marker and every date has a full accessible label | 1 |
| 4 | No appointments are loaded | The calendar renders | An empty month message and the demonstration notice appear, without provider-write controls | 1 |
| 5 | The viewport is 390px wide | The calendar is focused and scrolled | All columns are reachable inside the calendar container; the page and bottom navigation remain usable | 1 |
| 6 | The demonstration calendar is open | Previous/next/Today is activated by keyboard | The correct month/year appears, including year boundaries and leap February | 2 |
| 7 | A month has fictional appointments or none | The user navigates between months | Cards show their Lisbon date/time; an empty month remains honest | 2 |
| 8 | A fictional appointment is selected | Details are opened and closed with keyboard or Escape | Calendar context remains visible and focus returns to its trigger | 3 |

## Checkpoints

1. `calendar-view` — responsive empty month grid and today (UI).
2. `tee-12/2-calendar-navigation` — month navigation and fictional cards (UI).
3. `tee-12/3-appointment-details` — complementary detail panel (UI).

## Out of scope and open questions

- Live Google OAuth, synchronization, loading/error/permission states from a provider, booking writes, attendance updates, list/day/week views and backend/database changes.
- Appointment fixtures arrive in checkpoint 2; checkpoint 1 intentionally has no records or inactive controls suggesting unavailable behavior.
- The existing shell title remains Agenda for routing consistency; the reference calls the workspace Calendários. Demo disclosure and empty-state text are explicit improvements to the empty reference.
