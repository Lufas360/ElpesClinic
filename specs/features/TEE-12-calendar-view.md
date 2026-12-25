# TEE-12: Demonstration calendar view

Linear: https://linear.app/sumcap/issue/TEE-12 · Owner: Gonçalo · Status: approved

## References

- UI: `frontend-preview/#agenda`, [design.md](../../design.md), [components](../../docs/design/components.md) §Agenda / Calendários and [overlays](../../docs/design/overlays.md).
- Behavior: CAL-02 acceptance criteria. This approved UI slice does not complete CAL-02 synchronization or day/week views.
- Calendar plan approved on 10 October 2026. The author explicitly requested the first branch name `calendar-view`. On 11 October the author approved adding search and theme as the next two checkpoints in batch; appointment details follow later.

## Acceptance criteria

- [x] Checkpoint 1 replaces the Agenda placeholder with an empty seven-column monthly calendar, Sunday first, initially September 2026.
- [x] Complete weeks include subdued adjacent-month days; 24 September 2026 is the fixed demonstration today, marked visually and accessibly.
- [x] Portuguese headings, full accessible dates and an explicit empty state communicate the available behavior honestly. The demonstration sentence was removed at the author's request; no booking controls are shown.
- [x] At 390px the calendar scrolls inside its own focusable container, without horizontal page overflow; content clears mobile navigation.
- [ ] Checkpoint 2 adds month navigation, Today and appointment cards using fictional records only and explicit Europe/Lisbon display.
- [ ] Checkpoint 3 adds the reference header search and slash shortcut, filtering fictional appointments by contact/service.
- [ ] Checkpoint 4 adds the reference light/dark toggle and remembers the selected theme across reloads.
- [ ] Checkpoint 5 opens a keyboard-accessible complementary detail panel and restores focus on close.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | The application is open | Agenda is selected or opened directly | Agenda has a named September 2026 calendar and seven Sunday-first columns | 1 |
| 2 | September 2026 is visible | The boundary weeks are read | August 30/31 and October 1–3 surround September; September 1 is Tuesday | 1 |
| 3 | The demonstration is open | Dates are read visually or with a screen reader | Only September 24 has today's marker and every date has a full accessible label | 1 |
| 4 | No appointments are loaded | The calendar renders | An empty month message appears, without provider-write controls | 1 |
| 5 | The viewport is 390px wide | The calendar is focused and scrolled | All columns are reachable inside the calendar container; the page and bottom navigation remain usable | 1 |
| 6 | The demonstration calendar is open | Previous/next/Today is activated by keyboard | The correct month/year appears, including year boundaries and leap February | 2 |
| 7 | A month has fictional appointments or none | The user navigates between months | Cards show their Lisbon date/time; an empty month remains honest | 2 |
| 8 | A fictional appointment is selected | Details are opened and closed with keyboard or Escape | Calendar context remains visible and focus returns to its trigger | 5 |
| 9 | Agenda has appointments | A contact or service is searched | Only matching cards remain; matching ignores accents/case and surrounding spaces; no match has a distinct empty state | 3 |
| 10 | The app is open | Slash is pressed outside editable fields, or a search is submitted from another route | Slash focuses the header search; Enter opens Agenda with the query (since [TEE-34](TEE-34-one-clinic.md), Contactos); typing slash in an editable field remains normal | 3 |
| 11 | A query is active | It is cleared or the month changes | Clearing restores cards; navigation preserves the query and correctly distinguishes empty-month from filtered-empty | 3 |
| 12 | Either theme is active | Toggle is used by keyboard and the app reloads | Palette and accessible toggle label update; preference survives reload; unavailable storage does not prevent toggling | 4 |

## Checkpoints

1. `calendar-view` — responsive empty month grid and today (UI).
2. `tee-12/2-calendar-navigation` — month navigation and fictional cards (UI).
3. `tee-12/3-header-search` — reference search bar and appointment filtering (UI).
4. `tee-12/4-theme-toggle` — reference dark palette and saved preference (UI).
5. `tee-12/5-appointment-details` — complementary detail panel (UI, later).

## Approved header behavior

- Header search filters the current Agenda month live. On other routes, submitting with Enter opens Agenda with the query; since [TEE-34](TEE-34-one-clinic.md) it opens Contactos, and Jornada and Contactos filter their own lists. It searches fictional appointment contact names and services; it does not introduce contact management or provider calls. Query stays available across month/page navigation and is not persisted.
- The slash shortcut does not intercept modified keys or typing in input, textarea, select or contenteditable elements. Search remains labeled and keyboard operable, with a truthful filtered-empty message.
- Theme uses the preview's white/teal and dark/orange palettes. Default is light; a saved valid preference overrides it (versioned local key `elpes-clinic:theme:v1`, values `light`/`dark`). Storage failures are tolerated. The root exposes `data-theme` for the selected palette. The icon button names the action “Ativar modo escuro” or “Ativar modo claro”, indicates whether dark mode is pressed, and has a visible focus ring and a 44px mobile target. Changing theme preserves the current query/month.

## Out of scope and open questions

- Live Google OAuth, synchronization, loading/error/permission states from a provider, booking writes, attendance updates, list/day/week views and backend/database changes.
- Appointment fixtures arrive in checkpoint 2; checkpoint 1 intentionally has no records or inactive controls suggesting unavailable behavior.
- The existing shell title remains Agenda for routing consistency; the reference calls the workspace Calendários. Empty-state text is an explicit improvement to the empty reference. The author requested removal of the demonstration sentence after checkpoint 2 review.

## Checkpoint 2 details

- Appointment cards are read-only until checkpoint 3 adds details. They use the reference's explicitly synthetic records, store UTC start instants and derive the Lisbon day/time for display. Attendance state is visible as text alongside its color, with full contact names in accessible card labels; no RSVP or state changes are implied.
- Navigation is keyboard accessible, includes year boundaries and leap months, and Today returns to the fixed demonstration date. Outside-month cells do not show appointments from another month, matching the reference.
- List/day/week views remain outside this approved slice. Month navigation controls retain the reference styling and grow to 44px targets on mobile as recommended by the component contract.
- Checkpoint 1 was signed off by the author's request to continue on 10 October 2026.
- After checkpoint 2 review, the author requested removal of the shared footer shown in their screenshot (issue identifier and fictional-data sentence). This approved shell adjustment removes the footer on all routes, including Agenda; mobile content still clears the fixed navigation.
