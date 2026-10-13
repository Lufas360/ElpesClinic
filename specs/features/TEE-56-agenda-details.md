# TEE-56: Unified agenda and appointment details

Linear: https://linear.app/sumcap/issue/TEE-56 · Owner: Gonçalo · Status: approved

## References

- UI: `frontend-preview/#agenda`, [design.md](../../design.md), [components](../../docs/design/components.md) §Agenda / Calendários and [overlays](../../docs/design/overlays.md).
- Behavior: the frontend slice of TEE-56, building on [TEE-12](TEE-12-calendar-view.md) and [TEE-13](TEE-13-demo-booking.md).
- Integration source: `origin/TEE-56/doctor-appointment` at `4430ee3`; retain the appointment-list table structure while adapting it to the existing UTC records. Base: `tee-13/2-session-booking`. This is an integration checkpoint, not a Git merge of the source branch.
- Three checkpoints approved on 13 October 2026. Mode: supervised (default).

## Acceptance criteria

- [ ] Calendar and appointment list share records, month navigation, search and session booking. The calendar is the initial view; two view buttons and a Mês/Lista selector stay synchronized.
- [ ] The list shows date, Lisbon time, contact, service and state in chronological order. Empty months and searches without matches remain distinct. Tables scroll inside their own container at 390px; keyboard users can reach that container.
- [ ] Selecting an appointment in either view opens the reference complementary details panel, with Lisbon time, contact and available operational fields. Missing metadata is labeled honestly.
- [ ] Closing details with its button or Escape restores focus; selecting another appointment updates the panel. Calendar context remains visible on desktop, with a scrollable side overlay on mobile.
- [ ] State changes update that appointment in both views for this session only, announce the change, and never change a journey stage or imply a provider write.
- [ ] The contact action opens the reference popup with name, interest/channel, Etapa da jornada and Guardar no exemplo; explicit save persists the fictional contact stage in this session and close discards drafts. It returns to the panel without changing appointment attendance.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | September agenda | Switch views with buttons or selector | One view is selected; same appointments appear in chronological order | 1 |
| 2 | A month and search are selected | Switch calendar/list and navigate | Both views preserve filters and month; accent/case-insensitive search remains working | 1 |
| 3 | Empty month or a search without matches | Open list | Correct distinct empty message, with no invented rows | 1 |
| 4 | A new fictional session booking | Switch views | The same booking appears without losing existing appointments | 1 |
| 5 | UTC instant crosses the Lisbon midnight boundary | Open its month in list | Correct Lisbon date/time and month grouping | 1 |
| 6 | Mobile width or keyboard-only use | Switch views, scroll table, use navigation | No horizontal page overflow; visible focus and reachable controls | 1 |
| 7 | Either agenda view | Select appointment, select another, close or Escape | Correct details; restored focus; no duplicate panels | 2 |
| 8 | Selected appointment lacks metadata or becomes hidden by filters/month | Inspect details or change context | Missing values are honest; stale details do not describe a different appointment | 2 |
| 9 | Mobile / dark theme | Open details | Readable panel, internal scrolling, accessible close, no page overflow | 2 |
| 10 | Appointment details | Change state and switch views | Only chosen record changes; state persists in session, not a provider write or stage change | 3 |
| 11 | Details with a contact | Open and close contact dialog by keyboard | Only one modal; available fictional information; focus returns to panel | 3 |
| 12 | A linked fictional contact | Edit and save its stage, or dismiss a draft | Explicit saves persist across appointments/routes; dismissal discards; attendance stays independent | 3 |
| 13 | A newly booked contact shares an existing name | Open its popup | A separate contact ID, unknown origin and new stage prevent name-based identity merging | 3 |

## Checkpoints

1. `tee-56/1-agenda-views`: unify calendar and appointment list (UI).
2. `tee-56/2-appointment-details`: select and inspect appointments (UI).
3. `tee-56/3-detail-actions`: session state and contact actions (UI).

## Out of scope and open questions

- Google authorization, synchronization, provider writes, persistent storage, journey-stage synchronization, rescheduling and cancellation flows.
- Appointment-detail triggers and contact interactions arrive in checkpoints 2 and 3. Checkpoint 1 shows plain contact text in the table to avoid an inactive action.
- Preserve existing search, themes and validated booking rather than adopting the source branch's placeholder monthly grid or duplicate booking form.
- The author corrected checkpoint 3 on 13 October 2026 to require the complete reference contact popup, including explicit local journey-stage edits. This replaces the initial read-only contact-dialog interpretation; no provider writes or attendance-stage synchronization is added.
