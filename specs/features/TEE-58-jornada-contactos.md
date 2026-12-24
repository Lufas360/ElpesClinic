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
| 18 | A contact with old activity | A message, a note, a task, a move, a consent decision or a change to an appointment happens, here or in Google | "Última atividade" is the latest of them. A change made in Google, or an appointment imported from it, counts if the sync or the import happens while the appointment is still ahead. Time passing, an export, a sync that finds an old or cancelled event again and an event moved after its attendance was recorded don't count | 2, 6 |
| 19 | A withdrawn contact, 13 months on the board, who wrote last week | The retention rule runs | The contact is not due for anonymization | 2 |
| 20 | A contact two people have open | Both save, one after the other or at the same moment | The second gets 409 and nothing is lost | 3 |
| 21 | An edit that adds a phone or email another contact has, or takes away what two of them shared | Staff save | It is saved, and a possible duplicate is flagged with everything the two share now, or nothing any more. Pairs staff decided on stay as they were | 3 |
| 22 | A staff member and an administrator | They read or edit the citizen card number | Only the administrator can, and every reading is audited. Staff can read the address, and only the administrator changes it | 3 |
| 23 | Two contacts for the same person | Staff choose which one stays and merge them | One contact and one card, with the appointments, conversations, tasks, notes, leads and refusals of both, on every page | 4 |
| 24 | No contacts, no matches, a slow or failed request | Staff open Contactos | Each state is shown, with a way to try again, also without a connection | 5 |
| 25 | An unlinked conversation | Staff create a contact from it | The contact has the channel as its source, and a WhatsApp number as its phone, and is linked. If the conversation changed meanwhile, or already has a contact, no other contact is created | 3, 7 |
| 26 | The board on a phone or by keyboard | Staff move a card | It works without dragging | 8 |
| 27 | A move that fails | Staff drop the card | The card goes back and the reason is shown | 8 |
| 28 | Two people who give each other a task at the same moment | Both save | Both tasks are created | 2 |
| 29 | A contact with a card, conversations and appointments | Staff open the record from any page | It shows the same card, conversations and appointments as the board, the inbox and the agenda, and nobody else's, all from the same moment; a colleague's personal appointment stays private. An appointment on a clinic calendar that is no longer active stays in the record, though the agenda doesn't show that calendar | 3 |
| 30 | Contacts from several sources, some with an interest | Staff filter the list by source, alone or with a search | Only matching contacts are listed and counted, each with its interest | 3 |
| 31 | Contacts that share a phone or an email | Staff open the possible duplicates | Newest first, each pair shows both contacts and what they share now. Pairs already decided, pairs an edit set apart and people who left the contact list are not in it | 4 |
| 32 | A possible duplicate | Staff say they are two people | The pair leaves the list for good, also if they share something else later, and both contacts stay as they are. The same answer twice changes nothing; a different answer from someone else gets 409 | 4 |
| 33 | Two contacts at different points of the journey | Staff merge them, and perhaps a third later | The card is as far along the board as either was, since when they got there. Desistiu stays only when it was their latest step, with the reason given then. The history shows the steps of both and the merge | 4 |
| 34 | Two contacts with different details | Staff merge them | The one that stays keeps its own and gets what it lacks, except an owner or service that was retired; source, campaign and entry date are those of whoever came first; the earliest first consultation stays the first. The audit shows what changed | 4 |
| 35 | A contact that was merged, once or more | Someone opens an old link to it, or from an old page books for it, records a refusal, changes it or links a conversation to it | The link shows the contact that stayed, with everything of theirs and nothing of anyone else's, also if that one is merged again while the page is read. A link to the old card shows the whole history. The booking and the refusal are for that one; the change and the conversation are refused | 4 |
| 36 | A booking, an import from Google, a confirmation, a refusal or a link under way | The same contact is merged, and perhaps the one that stays right after | The booking or import ends with the contact that stayed, also when the request waited for the merge, is sent again or uses a calendar connected meanwhile. A booking that Google has, even if only an export got it there, is the first consultation if another one failed or is still under way. The upgrade goes through everyone's bookings by the same rule, in the order in which Google took them. If their first consultation is still on, their card gets the steps it missed, whatever the old rule did with it for another booking, unless staff have moved it since. Someone who has been to any consultation stays in Realizada. The confirmation is sent once and doesn't hold up others; the refusal is not lost; nothing is left with the one that is gone | 4 |
| 37 | A page that shows a possible duplicate | A colleague corrects one of the two, or its stage or interest, and staff then decide from that page | 409 and nothing changes; after looking again, the decision is accepted | 4 |
| 38 | A withdrawn contact, 13 months silent, merged into someone still active | The retention rule runs | Neither is due. Once the one that stayed is due, only that one is listed | 4 |
| 39 | Many contacts | Staff search by name, phone or email, choose a source or change page | The list, its count and its pages show only the matches, from the first page. Until they are there, from the first letter typed, nothing of the list before passes for them. Clearing the filters shows everyone again | 5 |
| 40 | The new-contact form | Staff save it with a name and, if they have them, a phone, an email, a source and an interest | The contact is created once and the list starts with it, whatever it showed before and however many share the name. A wrong field, also an interest retired while the request waited, says so beside it and keeps what was typed; the retired one stays shown, as unavailable, until staff choose again. Closing with changes asks first | 5 |
| 41 | A new contact whose answer was lost | Staff confirm the same request | There is one contact, also if in between a colleague changed or merged it, the session ended, a colleague signed in or the interest was retired. Until it is confirmed the form sends nothing else, and no other request passes for it. Only when the answer names a wrong value was nothing saved, and staff can correct it | 5 |
| 42 | A contact in the list | Staff book an appointment from its row | The booking is for that contact, by the name they have now, also when the list no longer finds them. The page says when, and the list is read again. The form stays open while it saves, whatever the browser does, Back included, also when the page was opened straight from another site, so a refusal is always seen | 5 |
| 43 | Data on screen | Staff save a change anywhere in the app | Everything shown is read again, so every page agrees. Contactos also reads again when the window gets focus and every 30 seconds, for what colleagues change. When any answer says that the session ended, everything that Contactos and the booking form show is hidden at once, under every filter and in open dialogs too, until it was read again. Nothing typed is lost meanwhile. The older pages and dialogs follow in TEE-34 (test case 13) | 5 |
| 44 | One contact in Contactos, in a conversation and in the agenda | Staff open them from any of the three | The same record opens, with their details, journey, appointments and conversations. A conversation without a contact offers none. Closing it returns to where they were, and that page shows what was changed | 6 |
| 45 | The journey in a record | Staff change the stage, the owner or the interest, together or not | Only what changed is saved, once. Desistiu asks for the reason first. An owner or a service that was retired stays shown while the card has it or staff have chosen it | 6 |
| 46 | The details in a record | Staff edit them | Only what changed is saved. A wrong field says so beside it and keeps what was typed. Only the administration sees the address and the citizen card fields, and reads the number when they ask for it | 6 |
| 47 | A change in a record that a colleague overtakes, or whose answer is lost | Staff save | What a colleague saved is shown beside the field, and is only replaced when staff save again. After a lost answer the record is read to find out whether it is saved. What the server refused is never said to be saved, nor is a colleague's reason for giving up taken for theirs | 6 |
| 48 | The tasks and notes of a contact | Staff add or close a task, or write a note | It happens once, also when its answer was lost, even if the contact was merged before staff confirm. Open tasks say when they are due, who has them, who has to act and whether they are late | 6 |
| 49 | The history of a contact | Staff open it | Every step says from where to where, when, who and why, newest first. Merges and other sources are named, and a code the page doesn't know is shown as unknown | 6 |
| 50 | Something typed in a record | Staff look at another view of it, or leave, or the session ends | Nothing is lost between views or while the session is over, and leaving asks first | 6 |
| 51 | A record that is loading, failed, refused, missing or out of date | Staff open it | It says which, and how to try again | 6 |
| 52 | Pairs of contacts that may be one person | Staff open "Possíveis duplicados" in Contactos | The tab says how many there are. Each pair shows both contacts and what they share, and opens either. A search goes back to the list until it is cleared | 7 |
| 53 | A pair that is one person | Staff choose who stays | The question names who stays and who leaves, says which phone or email is lost and that it can't be undone. The merge happens once, the pair leaves the list, and every page shows one person | 7 |
| 54 | A pair that is two people | Staff say so and confirm | The pair leaves the list, and both contacts stay | 7 |
| 55 | A pair that a colleague corrects or decides meanwhile, or a decision whose answer is lost | Staff decide | The question shows the correction before they decide again, or says that the pair is no longer to decide. After a lost answer the same request can be sent again | 7 |
| 56 | A conversation without a contact | Staff create one from it | The name starts from the profile and can be changed. The new record opens, and the conversation shows its contact. The contact also opens when only the answer was lost or a colleague was faster | 7 |
| 57 | Contacts in several stages, one with a late task, one in a stage this page doesn't know | Staff open Jornada | The seven stages in order, each with how many there are. Every card shows name, interest, source, owner and last activity, and says that a task is late. No card is hidden: the unknown stage gets its own column | 8 |
| 58 | Many cards | Staff search by name or interest, choose a source or an owner, or sort by name | Only matching cards are shown and counted, on the board and as a list, whatever the accents or capitals. Clearing shows everyone again | 8 |
| 59 | A card | Staff drag it to another stage | It is there at once, and saved once. Dropping it where it was does nothing. If a colleague moved it meanwhile it goes where they put it, and the page says so. After a lost answer the board is read to find out where it is | 8 |
| 60 | A card | Staff choose "Mover", by keyboard or on a phone, or drag it to Desistiu | A question asks for the stage, and for the reason when they gave up. After the move the focus is on the card, wherever it went. A colleague's reason is never taken for theirs | 8 |
| 61 | A card | Staff open the contact, book for them, or add a new contact | The same record, booking form and new-contact form as in Contactos open, and the board shows what was saved, whatever it was filtered by | 8 |

## Checkpoints

1. `tee-58/1-journey-api`: board, history, move, owner, service, staff list (logic)
2. `tee-58/2-crm-activity`: notes, closing tasks, last activity (logic)
3. `tee-58/3-contact-edits`: edit contacts, citizen card, contact record, create from a conversation (logic)
4. `tee-58/4-duplicates`: list and resolve possible duplicates (logic)
5. `tee-58/5-contactos`: list, search, source filter, new contact, book from the list, refresh after every change (UI)
6. `tee-58/6-contact-record`: one contact record, opened from Contactos, the inbox and the agenda (UI)
7. `tee-58/7-duplicates-page`: possible duplicates and merging, create a contact from the inbox (UI)
8. `tee-58/8-jornada`: board, move by dragging or by menu (UI)

## Out of scope and open questions

- What moves a card besides staff on the board stays as decided: recording attendance at the first consultation, the only automatic step (RF-11), and booking that consultation, a manual step of whoever booked it, or of whoever exported it when Google had refused the booking. Importing an event from Google moves no card. Rebooking after a no-show does not move the card; staff move it (data-model.md, question 1).
- A merge can't be undone, so it names both contacts and asks first (checkpoint 7). It settles one pair: a third contact is listed against the one that stays only if they share a phone or email. When both used WhatsApp, the person has two numbers, and confirmations and reminders ask staff which one to use, as they already do.
- Who may correct a stage is still open (requirements.md §6). Until then any signed-in staff member can.
- Only the administration changes a contact's address, because rgpd-tecnico.md §2 lets staff only read "NIF / Morada de Faturação". If reception should type it, that line has to change first.
- Correcting the reason of a card that is already in Desistiu means moving it out and back.
- Erasing personal data (`anonymize_contact`) is TEE-48. It must include the contacts merged into the one being erased. It must also clear what staff write: notes, task titles and the reasons for moving a card. `StageHistory` refuses every update today: its trigger needs the exception that consent proof already has (`append_only_except_cleared`), and `reason` has to accept NULL for that exception to apply.
