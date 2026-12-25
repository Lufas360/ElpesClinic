# TEE-55: What ad campaigns cost and bring

Linear: https://linear.app/elpesclinic/issue/TEE-55 · Owner: Luís Henriques · Status: approved with the plan of 23 December 2026

## References

- UI: [design.md](../../design.md), [components](../../docs/design/components.md) (Campanhas). The preview has nothing like it, so the numbers join the table of [TEE-53](TEE-53-campanhas.md)
- Behavior: RF-29 in [requirements.md](../requirements.md); [meta-ads.md](../../docs/engineering/meta-ads.md); Linear acceptance: "metrics load from a Meta test ad account, refresh safely, and stale or failed fetches are visible"

## Acceptance criteria

- [ ] Beside the people that each ad campaign brought, staff see what it spent, how many people saw it and how many clicked, for the same days.
- [ ] They see what a contact from an ad cost.
- [ ] Numbers that are loading, old or missing are shown as such, never as zero.

## What the numbers mean

- **Gasto, alcance, cliques:** as Meta counts them, by the ad account's clock. Reach is people, so it has no total. Clicks are those on the ad's link.
- **Custo por contacto:** what the campaign spent, divided by the people whose first contact came from it in the same days. Someone who saw the ad on the last day and wrote the day after belongs to the next period.
- Meta corrects its numbers for up to 28 days and doesn't give those of an archived campaign.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Campaigns that ran on some days, and one that nobody saw | Staff ask for a period | Each has its spend, reach and clicks of those days, both ends included. The one nobody saw has zeros | 1 |
| 2 | People who came from a campaign that the app hadn't seen yet | The same | They are under its name, also on a page that was already open | 1 |
| 3 | Meta refuses, asks to wait, no longer allows the connection, isn't set up or can't be reached | The same | They are told which. No number is made up | 1 |
| 4 | Days in the wrong order, or nobody signed in | The same | Meta isn't asked | 1 |
| 5 | Contacts from ads and from elsewhere | Staff open Campanhas | Ad campaigns have spend, reach, clicks and the cost per contact, once for each campaign, whichever way its people came in. The others have a dash. A campaign that people saw and nobody came from has a row too. The totals have the spend and the cost per contact, without the contacts of campaigns that have no numbers | 1 |
| 6 | No campaign on Meta | The same | The page is as it was before, also when the connection isn't set up | 1 |
| 7 | Meta takes its time | The same | The contacts are there at once, and the page says that the numbers are on their way | 1 |
| 8 | Meta fails, or there is no connection | The same, or the page reads them again | It says why and how to try again, also when nobody came from an ad in those days. The contacts stay, and so do numbers read before, with when that was. Someone who may not see them any more doesn't | 1 |
| 9 | A period | Staff choose another | The numbers of one never stand beside the contacts of the other | 1 |
| 10 | The page stays open, or staff come back to it | Time passes | Meta is asked every 15 minutes, and when they come back after 5 at the earliest. After a change to a campaign it is asked again at once | 1 |

## Checkpoints

1. `tee-55/1-campaign-metrics`: Meta's numbers and the page that shows them (UI)

## Out of scope and open questions

- Which numbers the clinic wants to decide by hasn't been asked: DEC-04 is still open. These are the three that RF-29 names, and the cost they add up to.
- Nothing was tried with Meta itself: that needs a token and an ad account that has run ads.
- Numbers per ad or audience: Ads Manager.
