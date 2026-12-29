# TEE-58: Jornada and Contactos

Linear: https://linear.app/elpesclinic/issue/TEE-58 (with TEE-8, TEE-9 and TEE-10) · Status: approved for building on 23 December 2026

## References

- UI: `frontend-preview/#jornada` and `#contactos`, [design.md](../../design.md), [components](../../docs/design/components.md) (Jornada, Contactos, required states), [overlays](../../docs/design/overlays.md).
- Behavior: RF-01 to RF-07, RF-11, RF-22, RNF-01, RNF-03, RNF-07 and RNF-09 in [requirements.md](../requirements.md); the contacts, journey and scheduling sections of [data-model.md](../../docs/engineering/data-model.md); R-STATE-STAGE.
- Builds on [TEE-8 contact identities](TEE-8-contact-identities.md), [contact search](TEE-58-messaging-contact-search.md) and the [follow-up boundary](TEE-58-messaging-follow-up-boundary.md).

The preview still shows six stages. The app uses the seven in RF-06; updating the preview is TEE-52.

## Acceptance criteria

- [ ] A fictional contact can be taken across the whole board, and its history shows each step: from, to, who, when and why.
- [ ] The board shows the seven stages of RF-06 in order, with exactly one card per person. Contacts that were archived, merged or anonymized are not on it.
- [ ] Staff move a card by dragging it or through a menu that works by keyboard and on a phone. Both do the same thing.
- [ ] Moving to Desistiu needs a reason. Moving a card never changes an appointment.
- [ ] Two people changing the same record never overwrite each other: the second one is told that it changed.
- [ ] Contacts can be created and edited. A shared phone or email only flags a possible duplicate, and staff decide whether to merge.
- [ ] Follow-up tasks have a next action, a date and an owner. Staff can tell "a clínica tem de responder" from "à espera do contacto", see what is overdue, and close tasks.
- [ ] "Última atividade" reflects real activity, whichever page it happened on.
- [ ] The same contact shows the same name, stage, owner and tasks on every page.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Cards in several stages | Staff open the board | Cards come in board order, longest in the stage first, with contact, source, interest, owner and last activity | 1 |
| 2 | Archived, merged and anonymized contacts | Staff open the board | Their cards are not returned | 1 |
| 3 | A board of any size | Staff open the board | The number of database queries does not grow with the number of cards | 1 |
| 4 | Cards with different owners and services | Staff filter | Only matching cards are returned | 1 |
| 5 | A card | Staff move it to another stage | Stage, time in stage and version change; one manual history row and one audit event are written | 1 |
| 6 | A card someone else just changed | Staff move or reassign it with the old version | 409, and nothing changes | 1 |
| 7 | Two people changing one card at the same instant | Both send the same version | Exactly one change happens, and its answer shows what that request wrote | 1 |
| 8 | Any card | Staff move it to Desistiu with a blank reason | 400 on `reason`, and nothing changes | 1 |
| 9 | A card in Desistiu | Staff move it out | The card's current reason is cleared and the history keeps it | 1 |
| 10 | A card already in a stage | Staff move it to the same stage | Refused with `same_stage`; no history row | 1 |
| 11 | An archived, merged or anonymized contact | Staff move or reassign its card | Refused with `contact_unavailable` | 1 |
| 12 | A card whose contact has an appointment | Staff move the card | The appointment is untouched | 1 |
| 13 | A card, and active and inactive staff and services | Staff set, replace or clear its owner or interest | Active ones are stored and audited; inactive ones are refused, also when they are retired while the change waits, and retiring them waits for an assignment in progress; repeating the same value changes nothing | 1 |
| 14 | A card that was moved several times | Staff read its history | Newest first, with who did each step, including who recorded the attendance; a step nobody did, such as a website lead, has no name | 1 |
| 15 | A card being moved while the same contact is booked for a first consultation | Both run at once | Neither blocks the other for good. A move that waited for the booking is told that the card changed. A booking that waited for the move still takes the card to 1ª consulta marcada, unless the move took it to Faltou, Realizada or Desistiu, and the history keeps both steps | 1 |
| 16 | An open task | Staff close it, twice or from two places | It is done once; a stale version of a changed task gets 409 | 2 |
| 17 | A contact | Staff add a note | It is stored encrypted, shown newest first, and never copied to the audit log | 2 |
| 18 | A contact with old activity | A message, a note, a task, a move, a consent decision or a change to an appointment happens, here or in Google | "Última atividade" is the latest of them. A change made in Google counts if it is synced while the appointment is still ahead. Time passing, an export and a sync that finds an old or cancelled event again don't count | 2 |
| 19 | A withdrawn contact, 13 months on the board, who wrote last week | The retention rule runs | The contact is not due for anonymization | 2 |
| 20 | A contact two people have open | Both save, one after the other or at the same moment | The second gets 409 and nothing is lost | 3 |
| 21 | An edit that adds a phone or email another contact has, or takes away what two of them shared | Staff save | It is saved, and a possible duplicate is flagged with everything the two share now, or nothing any more. Pairs staff decided on stay as they were | 3 |
| 22 | A staff member and an administrator | They read or edit the citizen card number | Only the administrator can, and every reading is audited. Staff can read the address, and only the administrator changes it | 3 |
| 23 | Two contacts for the same person | Staff merge them | One card, with the appointments, conversations, tasks, notes, leads and refusals of both | 4 |
| 24 | No contacts, no matches, a slow or failed request | Staff open Contactos | Each state is shown, with a way to try again | 5 |
| 25 | An unlinked conversation | Staff create a contact from it | The contact has the channel as its source, and a WhatsApp number as its phone, and is linked. If the conversation changed meanwhile, or already has a contact, no other contact is created | 3, 5 |
| 26 | The board on a phone or by keyboard | Staff move a card | It works without dragging | 6 |
| 27 | A move that fails | Staff drop the card | The card goes back and the reason is shown | 6 |
| 28 | Two people who give each other a task at the same moment | Both save | Both tasks are created | 2 |
| 29 | A contact with a card, conversations and appointments | Staff open the record from any page | It shows the same card, conversations and appointments as the board, the inbox and the agenda, and nobody else's, all from the same moment; a colleague's personal appointment stays private. An appointment on a clinic calendar that is no longer active stays in the record, though the agenda doesn't show that calendar | 3 |
| 30 | Contacts from several sources, some with an interest | Staff filter the list by source, alone or with a search | Only matching contacts are listed and counted, each with its interest | 3 |

## Checkpoints

1. `tee-58/1-journey-api`: board, history, move, owner, service, staff list (logic)
2. `tee-58/2-crm-activity`: notes, closing tasks, last activity (logic)
3. `tee-58/3-contact-edits`: edit contacts, citizen card, contact record, create from a conversation (logic)
4. `tee-58/4-duplicates`: list and resolve possible duplicates (logic)
5. `tee-58/5-contactos`: list, shared contact record, create from the inbox (UI)
6. `tee-58/6-jornada`: board, move by dragging or by menu (UI)

## Out of scope and open questions

- What moves a card besides staff on the board stays as decided: recording attendance at the first consultation, the only automatic step (RF-11), and booking that consultation, which `book_appointment` records as a manual step of whoever booked it. Rebooking after a no-show does not move the card; staff move it (data-model.md, question 1).
- Who may correct a stage is still open (requirements.md §6). Until then any signed-in staff member can.
- Only the administration changes a contact's address, because rgpd-tecnico.md §2 lets staff only read "NIF / Morada de Faturação". If reception should type it, that line has to change first.
- Correcting the reason of a card that is already in Desistiu means moving it out and back.
- Erasing personal data (`anonymize_contact`) is TEE-48. It must also clear what staff write: notes, task titles and the reasons for moving a card. `StageHistory` refuses every update today: its trigger needs the exception that consent proof already has (`append_only_except_cleared`), and `reason` has to accept NULL for that exception to apply.
