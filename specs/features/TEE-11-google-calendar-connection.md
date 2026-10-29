# TEE-11: Staff Google Calendar connection

Linear: https://linear.app/elpesclinic/issue/TEE-11 · Owner: David Gregório and Gonçalo Silva · Status: approved

## References

- UI: `frontend-preview/#agenda`, [design.md](../../design.md) §Layout and navigation, [components](../../docs/design/components.md) §Agenda / Calendários, [overlays](../../docs/design/overlays.md) §Connect / reconnect channel or calendar.
- Behavior: Linear TEE-11, [Google Calendar connection](../../docs/engineering/google-calendar.md), [backend stack](../../docs/engineering/adr/0001-backend-stack.md), and [data model](../../docs/engineering/data-model.md).

## Acceptance criteria

- [ ] Each signed-in staff member can authorize their own Google account from the Agenda and choose calendars they can access.
- [ ] The connection survives sign-out, server restarts, and access-token expiry while Google continues to honor the grant.
- [ ] The server stores the refresh grant encrypted; secrets never reach the browser, logs, fixtures, or API responses.
- [ ] Staff can distinguish disconnected, connecting, connected, and authorization-required states and reconnect after revocation.
- [ ] Calendar ownership and visibility are explicit; a personal calendar is not silently shared with other staff.
- [ ] Existing clinic-calendar writes retain their confirmed, idempotent behavior.
- [ ] A consultation created for a connected staff account is persisted in Django and in that account's primary Google Calendar. Reschedules and cancellations stay linked to the same event; direct Google changes reconcile back into Django.
- [ ] Personal consultations and their event details are visible only to the owning staff account. Provider failures never claim synchronization or create duplicate consultations.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Signed-in staff opens Agenda | Connection is unavailable | A connection action and honest status are visible without claiming Google access | 1 |
| 2 | Staff opens connection information | Close or press Escape | Scope is explained and focus returns to the trigger | 1 |
| 3 | Demonstration mode | Open Agenda | No live connection is implied | 1 |
| 4 | A grant is saved | Staff signs out or server restarts | The encrypted grant remains associated with that staff identity | 2 |
| 5 | Another staff member or unauthenticated caller | Request connection details | No grant or another staff member's connection is disclosed | 2 |
| 6 | Staff starts OAuth | Google returns a valid code and state | Only the initiating staff account gains the grant | 3 |
| 7 | OAuth is denied, replayed, or has invalid state | Return to Agenda | No grant is saved; an actionable error appears | 3 |
| 8 | A grant exists | Staff chooses an accessible calendar | The selected calendar and ownership are saved | 4 |
| 9 | Calendar access is missing or revoked | Choose or read it | The app refuses it and requests reconnection | 4–5 |
| 10 | Two staff accounts have grants | Read and sync events | Each request uses the correct grant and visibility rules | 5 |
| 11 | Google revokes or expires a grant | Open Agenda | Reconnect state appears without false success | 6 |
| 12 | Mobile width or keyboard navigation | Use connection UI | Controls remain reachable, visible, and contained | 1, 4, 6 |
| 13 | Staff A has a personal consultation | Staff A or B opens Agenda or its details | A sees the consultation; B sees neither its record nor details | 6 |
| 14 | A personal consultation was linked to account A | Staff reconnects a different Google account | The original Google account and primary calendar identities remain attached to the consultation | 6 |
| 15 | A staff account is connected | Create and retry a consultation | One Django appointment and one event in that account's primary Google Calendar; success only after confirmation | 7 |
| 16 | A linked personal consultation exists | Reschedule or cancel, including an uncertain response | Django and the same Google event converge without duplicate writes | 8 |
| 17 | A linked event changes directly in Google | Sync | Django records the new time or cancellation and preserves history | 8 |
| 18 | Staff books from Agenda or a provider is unavailable | Create a consultation | No calendar selector; visible pending/error state and recovery | 9 |
| 19 | Two calendars contain the same event ID | Read external events | A linked consultation stays private without hiding the unrelated event | 6 |

## Checkpoints

1. `tee-11/1-connection-shell` — connection action and states in Agenda (UI).
2. `tee-11/2-stored-grants` — encrypted per-staff grant (logic).
3. `tee-11/3-google-oauth` — secure authorization and reconnect (logic).
4. `tee-11/4-calendar-choice` — choose calendars and validate access (UI).
5. `tee-11/5-provider-routing` — personal read routing and reconnection states (logic and UI; combines the former checkpoint 6 at the user's request to simplify the remaining work).
6. `tee-11/6-primary-ownership` — primary appointment ownership and private reads (logic).
7. `tee-11/7-primary-booking` — confirmed, idempotent backend and Google creation (logic).
8. `tee-11/8-primary-changes` — owner-routed changes and Google reconciliation (logic).
9. `tee-11/9-agenda-primary` — connected booking UI and honest sync/error states (UI).

## Out of scope and open questions

- Google account passwords, patient records, and unrelated Google APIs are out of scope.
- Existing clinic-calendar appointments retain the clinic-wide grant. New consultations for a connected staff account target the primary calendar of that account. Other selected personal calendars remain read-only. Each appointment stores its owning connection, Google account subject and primary calendar ID at creation so reconnecting a different account cannot redirect later writes or confuse same-named events across calendars.
- Production activation still needs the clinic's OAuth client, authorized redirect URI, account ownership decision, and Google consent-screen publication. Refresh grants can be revoked or expire; permanent access cannot be promised.
