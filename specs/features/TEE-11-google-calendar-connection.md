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

## Checkpoints

1. `tee-11/1-connection-shell` — connection action and states in Agenda (UI).
2. `tee-11/2-stored-grants` — encrypted per-staff grant (logic).
3. `tee-11/3-google-oauth` — secure authorization and reconnect (logic).
4. `tee-11/4-calendar-choice` — choose calendars and validate access (UI).
5. `tee-11/5-provider-routing` — use the correct grant for reads and sync (logic).
6. `tee-11/6-connection-states` — revocation, failures, mobile review (UI).

## Out of scope and open questions

- Google account passwords, patient records, and unrelated Google APIs are out of scope.
- The current clinic-wide server grant remains in use until the per-staff provider routing checkpoint is complete. The connection UI must not present that grant as a personal connection.
- Production activation still needs the clinic's OAuth client, authorized redirect URI, account ownership decision, and Google consent-screen publication. Refresh grants can be revoked or expire; permanent access cannot be promised.
