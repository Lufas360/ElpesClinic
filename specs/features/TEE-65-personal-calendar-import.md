# TEE-65: Import selected personal Google events

Linear: https://linear.app/elpesclinic/issue/TEE-65/cal-08-import-selected-personal-google-calendar-events-as-appointments · Status: approved

## References

- UI: `frontend-preview/#agenda`, [design.md](../../design.md), [Agenda components](../../docs/design/components.md), [overlays](../../docs/design/overlays.md).
- Behavior: Linear TEE-65, [TEE-11 connection](TEE-11-google-calendar-connection.md), [TEE-64 clinic reconciliation](TEE-64-calendar-reconciliation.md), [Google connection](../../docs/engineering/google-calendar.md).

## Acceptance criteria

- A staff member sees unmatched events from their selected personal Google calendars as review candidates, identified by account, calendar and event ID. Another staff member cannot see or import them.
- A broken clinic grant does not block personal inventory or synchronization.
- A Google event becomes a backend consultation only after explicit selection and association with an existing contact. Repeated import returns the same appointment; a changed or cancelled event is refused.
- The Agenda offers **Sincronizar consultas** when personal candidates exist, even while the clinic calendar is unavailable. The review identifies the personal calendar, keeps unrelated events read-only and shows actionable errors.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Selected personal events, one linked | Inventory loads | Only the unmatched event is offered, with event identity and version | 1 |
| 2 | Two staff have the same calendar/event ID | Each loads inventory | Each sees only their own connection and linked records | 1 |
| 3 | Clinic grant fails | Personal inventory or refresh runs | Personal results remain usable | 1 |
| 4 | Personal grant fails | Inventory loads | No false missing event or import offer; reconnection is indicated | 1 |
| 5 | Staff chooses a personal event and contact | Import is confirmed twice | One private, linked backend appointment exists | 2 |
| 6 | Event changes, is cancelled, contact is invalid, or another staff imports | Import is requested | No false success or cross-account write | 2 |
| 7 | Personal-only difference and broken clinic grant | Agenda opens | Top review action appears and imports after contact selection | 3 |
| 8 | No differences or provider unavailable | Agenda opens | No misleading action; limitations are visible on desktop and mobile | 3 |

## Checkpoints

1. `tee-65/1-personal-inventory` — staff-private differences and independent refresh (logic).
2. `tee-65/2-personal-import` — explicit contact-linked, idempotent import (logic).
3. `tee-65/3-agenda-review` — top review action and personal error states (UI).
4. `tee-65/4-production-review` — production review repairs authorized by the maintainer on 11 November 2026: protect shared-event identity across owners and concurrent imports, reconcile recurring clinic occurrences after series changes, and retain overlapping events in the calendar and list. Tests must reproduce each defect before the repair, and G1, G2, and two independent G3 reviews must pass. This repair covers the combined Agenda PR #60 at the maintainer's explicit request.

## Boundaries

- Selected generic events stay read-only until staff explicitly import one. Google RSVP never records attendance.
- Existing clinic reconciliation and the ownership of existing personal consultations remain unchanged.
- Use fictional fixtures and no real account contents in gate artifacts.
