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

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | An open Agenda | A colleague books, moves or cancels, or corrects somebody's name | It shows within half a minute, or when the window gets focus. Google is asked again only when one of our appointments changed, and what is being typed stays. Once the session ended, nobody's appointments are shown | 1 |
| 2 | Unread conversations | Staff open Mensagens | The first one is shown but stays unread for the team, also while the page stays open | 1 |
| 3 | An unread conversation | Staff choose it, also when it is the one already shown | It is marked read, and so is what arrives while it is the chosen one. On a phone it comes into view. When it leaves the list, the next one shown stays unread, and so does the same one when it comes back by itself | 1 |
| 4 | Any page | Staff look at the top of it | Today's date in Lisbon, and no mention of demonstration data | 1 |

## Checkpoints

1. `tee-34/1-live-sync`: read by choice, live Agenda, real date everywhere (UI)
2. `tee-34/2-cross-links`: links between pages, search, and the whole journey of an enquiry as a test (UI)

## Out of scope and open questions

- Changes made directly in Google reach the app when somebody opens the Agenda or presses "Atualizar agenda". Doing it on a schedule needs a worker trigger, which belongs to the deployment (OPS-02).
