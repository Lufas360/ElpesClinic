# TEE-32: Dashboard with real numbers

Linear: https://linear.app/elpesclinic/issue/TEE-32 · Owner: Luís Henriques · Status: approved with the plan of 23 December 2026; the choice of numbers still needs the client (RF-20, "metrics open")

## References

- UI: `frontend-preview/#dashboard`, [design.md](../../design.md), [components](../../docs/design/components.md)
- Behavior: RF-20 in [requirements.md](../requirements.md); Linear acceptance: "dashboard reports pending work/upcoming appointments and agreed cohort counts without treating unknown outcomes as attendance"
- Builds on TEE-58: the board, the tasks and the contact record

## Acceptance criteria

- [ ] Staff see today's appointments, conversations to read, new contacts, contacts being followed up, the next appointment and the tasks to do.
- [ ] Every number is the one on the page it leads to.
- [ ] An appointment whose outcome nobody recorded is counted as that, never as attendance.
- [ ] What can't be read is said, and doesn't hide the rest.

## What the numbers mean

| Number | Counts | Leads to |
| --- | --- | --- |
| Consultas hoje | Today's appointments in Lisbon that aren't cancelled: still to happen, and over without a recorded outcome ("por registar") | Agenda |
| Conversas pendentes | Conversations with something to read, as in the navigation | Mensagens |
| Novos contactos | Cards in Novo contacto, and how many arrived there in the last 7 days | Jornada |
| Em acompanhamento | Cards in Acompanhamento, and the open tasks of everyone that are due today or late | Jornada |

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Appointments of today and tomorrow, some over, cancelled or attended, one just after midnight in Lisbon | Staff open the dashboard | Only today's count, by the day in Lisbon. Those over without an outcome are "por registar" | 1 |
| 2 | A board, unread conversations and tasks | Staff open the dashboard | The numbers are those of the board's columns and of the navigation | 1 |
| 3 | An appointment in progress, others cancelled or later | Staff look at the next appointment | It is the first that isn't over, with its day, time, length, contact, service, calendar and whether Google has it. The name opens the contact. With none in 60 days, it says so | 1 |
| 4 | Late, near and distant tasks, or more than five | Staff look at "A acompanhar" | They come by date, the late ones marked; each opens its contact where the task can be closed, and closing it takes it off the list. The rest appear when asked | 1 |
| 5 | Contacts from several channels | Staff look at "Contactos em movimento" | The six with the latest activity, all or of one channel, and each opens its contact | 1 |
| 6 | One of the four reads fails, is refused, or fails after having worked | Staff open the dashboard | The others are shown. A number that isn't known is "—", never 0. One message says what happened and tries again. Once the session ended, nothing is shown any more | 1 |

## Checkpoints

1. `tee-32/1-dashboard-live`: the page with its numbers, next appointment, tasks and contacts (UI)

## Out of scope and open questions

- The client hasn't chosen the metrics yet. These are the preview's four, defined so that each can be checked on its page. Conversion per campaign is TEE-53.
- Appointments in a colleague's personal Google calendar are private, so they don't count for others, as in the Agenda.
