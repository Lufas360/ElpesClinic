# TEE-53: Leads and conversion by campaign

Linear: https://linear.app/elpesclinic/issue/TEE-53 · Owner: Luís Henriques · Status: approved with the plan of 23 December 2026

## References

- UI: [design.md](../../design.md), [components](../../docs/design/components.md) (Campanhas). The preview only shows a landing-page study, so the numbers follow the patterns of Contactos and the dashboard
- Behavior: RF-03, RF-25, RF-27 in [requirements.md](../requirements.md); Linear acceptance: "counts per source/campaign match the contact records in tests, and unknown sources are shown as such"

## Acceptance criteria

- [ ] For a period, staff see how many people came from each campaign and source, how many booked and how many came to a consultation.
- [ ] The numbers can be checked against the contacts.
- [ ] A lead from an ad on Instagram that opens the landing page belongs to that ad's campaign.

## What the numbers mean

- **Contactos:** people whose first contact was in the period, by days in Lisbon. After a merge they are one person, with the first touch of whoever came first (RF-03). Whoever was archived or anonymized since still counts, though Contactos no longer lists them: most of them gave up, and without them an old campaign would look better than it was.
- **Origem:** where the person came from, with the same meaning as in Contactos. A campaign has a row for each, because an ad can lead to more than one form.
- **Marcaram:** those with an appointment that Google has and nobody cancelled, whenever it is.
- **Compareceram:** those who came to a consultation, as staff recorded it. An outcome nobody recorded is not attendance.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | People from two campaigns and from sources without one, some with several appointments | Staff ask for a month | Each campaign and source has its people, counted once, with those who booked and came: as many as Contactos has for that source, and those it stopped listing because they were archived or anonymized. A running campaign without people is listed with zeros; one that ended only with people | 1 |
| 2 | Appointments that are cancelled, refused by Google, or over without an outcome | The same | The first two are no booking. The last one is a booking, not attendance | 1 |
| 3 | People who came minutes before and after midnight in Lisbon at both ends | The same | Whole days in Lisbon, both included | 1 |
| 4 | The link of an ad with `utm_campaign`, which opens the landing page | Someone fills in the form | They belong to the ad's campaign. If the landing page has a campaign with the same name, `utm_source` decides. A link that says it is from elsewhere, such as a newsletter, is never an ad | 1 |
| 5 | Two contacts that turn out to be one person | Staff merge them | They count once, with what happened to both | 1 |
| 6 | Campaigns and sources with people | Staff open Campanhas | A row for each with its numbers and shares, those of one campaign together under its name, and the totals. An ad on Meta is marked as one. A source the page doesn't know is shown as unknown | 2 |
| 7 | A period | Staff choose another | The days are shown, by the calendar in Lisbon. Until the new numbers come the page says that it is loading: those of one period never stand under another | 2 |
| 8 | A period that is loading, failed or empty | Staff open it | It says which, and how to try again | 2 |

## Checkpoints

1. `tee-53/1-campaign-summary`: the counts, and campaigns of ads that lead to the landing page (logic)
2. `tee-53/2-campanhas-page`: the page with those numbers (UI)

## Out of scope and open questions

- Meta's own lead forms (RF-25, `process_meta_lead`) are TEE-29.
- Spend, reach and clicks are TEE-55.
- Requests stored before this change aren't looked at again: the app isn't in use yet (OPS-02), so there are none. An ad that the app gets to know after its first people came is TEE-54, case 7.
