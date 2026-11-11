# TEE-64: Reconcile backend appointments and Google Calendar

Linear: https://linear.app/elpesclinic/issue/TEE-64/cal-07-reconcile-appointments-between-backend-and-google-calendar · Status: approved

## References

- UI: `frontend-preview/#agenda`, [design.md](../../design.md) §Layout, [components](../../docs/design/components.md) §Agenda / Calendários, [overlays](../../docs/design/overlays.md).
- Behavior: Linear TEE-64, [Google Calendar connection](../../docs/engineering/google-calendar.md), [data model](../../docs/engineering/data-model.md), and TEE-11 personal calendar ownership.

## Acceptance criteria

- The Agenda presents the union of clinic backend appointments and events from the active clinic Google Calendar in the selected period. A linked appointment appears once, matched by calendar identity and Google event ID, never by title or time.
- Differences are labelled as backend only or Google only. A provider read failure is shown as unverified, not as a missing event. A moved event is not treated as missing. Cancelled appointments are never offered for recreation.
- Inactive development calendar appointments remain visible as backend-only historical records, clearly identified as inactive; no write to the real clinic calendar happens without explicit selection.
- A top-level **Sincronizar consultas** action appears when actionable differences exist and opens a review of individual records. Google-only calendar events become appointments only when staff select them as consultations and assign a contact.
- Every write is confirmed, idempotent and recoverable after uncertain provider responses. Existing personal calendar views and ownership remain unchanged.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | A backend appointment and matching Google event | Inventory is read | One matched item, keyed by calendar and event ID | 1 |
| 2 | A backend appointment whose Google event is absent | Inventory is read | Backend-only item | 1 |
| 3 | An inactive development calendar appointment | Inventory is read | Backend-only inactive item; its fictional provider is not called | 1 |
| 4 | A Google event without an appointment | Inventory is read | Google-only item, without creating a contact or appointment | 1 |
| 5 | Google read fails, or a linked event moved outside the period | Inventory is read | No false backend-only finding or write; error or moved state is explicit | 1 |
| 6 | Unauthenticated or another staff account | Inventory is requested | Access is refused or personal records stay private | 1 |
| 7 | Differences in the visible period | Agenda opens | Union displays once per record and the review action is visible and keyboard accessible | 2 |
| 8 | No differences, or provider verification is unavailable | Agenda opens | No actionable sync offer; the limitation is visible | 2 |
| 9 | An eligible backend-only appointment | Staff confirms export | One Google event is created and linked; retry does not duplicate it | 3 |
| 10 | A cancelled, stale or unsupported backend record | Staff requests export | No Google event is created; the reason is shown | 3 |
| 11 | An eligible Google-only event and chosen contact | Staff confirms import | One linked backend appointment is saved; retry does not duplicate it | 4 |
| 12 | A generic Google event, conflicting record or provider failure | Staff reviews or retries import | No silent consultation or false success | 4 |

## Checkpoints

1. `tee-64/1-reconciliation-inventory` — read-only inventory API and difference states (logic).
2. `tee-64/2-reconciliation-review` — unified Agenda and difference review action (UI).
3. `tee-64/3-backend-to-google` — confirmed, idempotent export (logic).
4. `tee-64/4-google-to-backend` — contact-linked import and action wiring (logic/UI).

## Out of scope and open questions

- Newsoft is not connected. Google RSVP never changes attendance. Generic Google events stay events unless staff explicitly import them as consultations.
- Selected personal Google calendars continue in their existing read-only flow; this reconciliation targets the clinic calendar.
- Inactive fictional records may be selected for export only through the review flow; the system never silently moves them into the live clinic calendar.
