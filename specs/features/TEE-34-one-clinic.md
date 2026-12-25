# TEE-34: The same clinic on every page

Linear: https://linear.app/elpesclinic/issue/TEE-34 · Owner: Luís Henriques · Status: approved with the plan of 23 December 2026

## References

- Behavior: Linear acceptance: "Synthetic enquiry flows through board, conversation, appointment and outcome; replay/revocation/conflict/mobile/access checks pass; each feature also includes its own tests"; RF-12, RNF-03
- Builds on TEE-58 (after any change everything on screen is read again) and TEE-32
- UI: [components](../../docs/design/components.md); no new screens

## Acceptance criteria

- [ ] What a colleague does shows on an open page without doing anything.
- [ ] A conversation counts as read only when somebody opened it.
- [ ] Pages lead to each other: a contact, a conversation and an appointment can be reached from wherever they are named.
- [ ] A fictional enquiry can be followed from the first message to the recorded outcome, and every page agrees at each step.
- [ ] Once the session ends, no page and no dialog names anybody, and nothing that was typed is lost.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | An open Agenda | A colleague books, moves or cancels, or corrects somebody's name | It shows within half a minute, or when the window gets focus. Google is asked again only when one of our appointments changed, and what is being typed stays. Once the session ended, nobody's appointments are shown | 1 |
| 2 | Unread conversations | Staff open Mensagens | The first one is shown but stays unread for the team, also while the page stays open | 1 |
| 3 | An unread conversation | Staff choose it, also when it is the one already shown | It is marked read, and so is what arrives while it is the chosen one. On a phone it comes into view. When it leaves the list, the next one shown stays unread, and so does the same one when it comes back by itself | 1 |
| 4 | Any page | Staff look at the top of it | Today's date in Lisbon, and no mention of demonstration data | 1 |
| 5 | A contact's record, opened from any page | Staff follow "Ver na agenda" beside an appointment, or "Abrir conversa" beside a conversation | The record closes, and asks first about anything typed. The agenda opens in that month with the appointment's details, or Mensagens with that conversation, in view, also when it is archived or far down the list. It then counts as chosen (case 3) | 2 |
| 6 | Cards on the board | Staff press the conversation icon | The contact's latest conversation opens. A contact without one has no icon | 2 |
| 7 | The dashboard's next appointment, the notice after a booking, a notification | Staff follow its link | That appointment opens, whatever was searched before | 2 |
| 8 | A link to an appointment or a conversation that is no longer there | Staff follow it | The page opens and says so. Nothing is chosen in its place | 2 |
| 9 | One appointment or conversation, opened by a link | Staff reload, go back and forward, or open the link in another tab | The same one is shown. Any address that leads nowhere opens the Dashboard | 2 |
| 10 | A page without a list to search: Dashboard, Mensagens, Campanhas | Staff search and press Enter | Contactos opens with that search. Agenda, Jornada and Contactos filter what they show, and stay. This replaces the second half of case 10 of [TEE-12](TEE-12-calendar-view.md), which is older than the contacts page | 2 |
| 11 | A page full of conversations | Staff open Mensagens or choose one | On a computer the open conversation starts at the top, beside a list that scrolls by itself. With "Apenas não lidas" it stays there until they choose another, though it is read by then | 2 |
| 12 | A fictional enquiry on WhatsApp | It goes from the first message to the recorded outcome, through the API and the task worker | After each step the contact list, the record, the board, the inbox, the agenda, Google's events, the tasks and the campaign numbers say the same about that person. What is delivered or sent twice counts once, a page from before gets a conflict, nothing is booked while Google refuses, and who isn't signed in sees none of it | 3 |
| 13 | Any page, also with something open on it: a dialog, an appointment's details, a reply being written | The session ends, or access is taken away | Nobody is named any more, on the page or in the dialog. The reason stands there, with a way to try again. Once staff are signed in, all of it is back as it was, with what they had typed and chosen, except a citizen card number, which has to be asked for again. Leaving a dialog meanwhile still asks before that is lost | 4 |
| 14 | Any dialog, also while it is saving | The browser closes it by itself, as Chrome does on a second Escape | It stays, so staff see how the save ended. When they leave it, the focus goes back to what opened it | 4 |

## Checkpoints

1. `tee-34/1-live-sync`: read by choice, live Agenda, real date everywhere (UI)
2. `tee-34/2-cross-links`: links between pages, and a search that finds people (UI)
3. `tee-34/3-end-to-end`: the journey of a fictional enquiry as a test
4. `tee-34/4-session-end`: every page and dialog when the session ends (UI)

## Out of scope and open questions

- Changes made directly in Google reach the app when somebody opens the Agenda or presses "Atualizar agenda". Doing it on a schedule needs a worker trigger, which belongs to the deployment (OPS-02).
