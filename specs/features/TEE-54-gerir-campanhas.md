# TEE-54: Manage ad campaigns

Linear: https://linear.app/elpesclinic/issue/TEE-54 · Owner: Luís Henriques · Status: approved with the plan of 23 December 2026

## References

- UI: [design.md](../../design.md), [components](../../docs/design/components.md) (Campanhas). The preview has nothing like it, so the forms follow the shared dialog
- Behavior: RF-28 in [requirements.md](../requirements.md); [meta-ads.md](../../docs/engineering/meta-ads.md); Linear acceptance: "staff can create, edit, pause and set budgets for a campaign against a Meta test ad account, with errors from Meta shown and recoverable"

## Acceptance criteria

- [ ] Staff create a campaign with a name, an objective and a daily budget. It starts paused.
- [ ] Staff change its name and budget, pause it and resume it.
- [ ] Nothing is shown as done before Meta confirms it, and nothing happens twice.
- [ ] What Meta refuses is explained beside the value it blames, and staff can correct it and send it again.

## What Meta keeps and what the app keeps

- Meta keeps the name, status, budget and numbers, and the app reads them each time. Staff also use Ads Manager, so a copy here would soon be wrong.
- The app keeps a `Campaign` row for each one, because leads belong to it (TEE-53).
- A campaign shows nothing until it has an ad set and an ad, with audience, place and image. Those are made in Ads Manager, and the page says so.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Campaigns on several pages of Meta's list, or an answer that is broken or never ends | The app reads them | All are read, however many there are, with amounts in cents. An incomplete answer, an amount that isn't one or a row of another account is a failure, never a short or empty list | 1 |
| 2 | A new campaign whose answer was lost | The same request is sent again | Meta has it once, and paused. Before Meta forgets the request, after seven days, it isn't sent any more, and the result stays unknown | 1, 2 |
| 3 | A request that Meta refuses | The app reads the refusal | A refused token or permission, too many requests, a campaign that is gone, a retired API version, a passing failure and a wrong value are told apart. For a wrong value there is Meta's own sentence for people and the value it blames. The token and Meta's internal text go nowhere | 1 |
| 4 | A token, account or version that is missing or malformed, or an odd campaign id | Anything is asked | Nothing leaves the server. A campaign of another account, which the token may see too, is neither shown nor changed | 1 |
| 5 | A local database with ad campaigns, in development | The app restarts | They are there, paused, with the same invented numbers. Production never has them | 1 |

## Checkpoints

1. `tee-54/1-ads-client`: the client for Meta's Marketing API, and its stand-in for development and tests (logic)
2. `tee-54/2-campaign-writes`: list, create and change campaigns, with audit (logic)
3. `tee-54/3-campaign-forms`: the same on the Campanhas page (UI)

## Out of scope and open questions

- Ad sets, ads, images and audiences: Ads Manager.
- Spend, reach and clicks on the page are TEE-55.
- Nothing was tried with Meta itself: that needs a token and a test ad account from the clinic.
