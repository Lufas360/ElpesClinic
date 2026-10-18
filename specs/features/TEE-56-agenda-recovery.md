# TEE-56: Restore appointment details and saving

Approved in chat on 18 October 2026. Mode: supervised.

## References

- UI: `frontend-preview/#agenda`, `design.md`, `docs/design/overlays.md`.
- API: `specs/features/TEE-56-agenda-api.md` and generated OpenAPI contract.

## Acceptance criteria

- Selecting a name in the appointment list opens the complementary detail panel with the selected appointment's available contact, service, date/time, timezone and state.
- Closing by button or Escape restores focus to the triggering name.
- Selecting another name updates the panel; month navigation closes stale details.
- Details remain usable at desktop and mobile widths.
- User clarification: Open contact matches the reference contact example dialog: uppercase name, service/source, fictional-data note and Guardar no exemplo action. Following the user's supplied expected open dropdown, offer six example options: Novo contacto, Pendência, 1ª consulta marcada, Faltou à 1ª consulta, 1ª consulta realizada, Desistiu. The backend retains its seven domain stages; an existing Acompanhamento is shown as the disabled current value until an example option is explicitly selected. Saving updates only the session's contact-stage example, keyed by contact UUID; closing without saving discards the draft. It does not change the appointment state or persist a journey mutation.
- User clarification: match all operational fields of the reference panel: duration, appointment owner, calendar, guests, room and booking origin, with matching icons, local state selector and an Open contact action.
- Demo fixtures supply explicit fictional operational metadata. Missing metadata is labeled as unavailable; no production contact linkage is inferred from names. Open contact displays the available fictional appointment contact context in the approved dialog shell.
- State changes update the selected appointment and list in this demonstration session only, without changing journey stages or claiming a provider write.
- Subsequent API checkpoint persists appointments, reports save errors and displays the created appointment in its month.

## Checkpoints

1. `tee-56/1-restore-appointment-details` — restore detail panel (UI).
2. `tee-56/2-persist-appointments` — load and save through the API (logic).

## Test cases

| Given | When | Then | Checkpoint |
| --- | --- | --- | --- |
| Appointment list | Select a name | Selected contact, service, date/time and state appear | 1 |
| Open details | Close with Escape or button | Panel closes and trigger regains focus | 1 |
| Open details | Select another appointment | Correct appointment replaces the previous one | 1 |
| Open details | Navigate to another month | Stale details close | 1 |
| Open details | Inspect operational fields | All reference labels and available values appear | 1 |
| Open details | Change state | List and re-opened details reflect the local change | 1 |
| Open details | Open and close contact | Contact context appears in one modal and focus returns to the panel | 1 |
| Valid booking | Save succeeds | Appointment survives reload and is shown in its month | 2 |
| Failed or pending booking | Save | Errors remain visible and duplicates are prevented | 2 |

## Scope

Checkpoint 1 displays available appointment data, including explicit fictional metadata in demonstration fixtures. Missing values are not fabricated. Provider synchronization and booking persistence belong to checkpoint 2; clinical records and production contact/stage edits are excluded.
