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
| 5 | A local database with ad campaigns, in development | The app restarts | They are there, running or paused as they were, with the same invented numbers. Production never has them | 1, 2 |
| 6 | Campaigns on Meta, some made or changed in Ads Manager | Staff read the list | It shows what Meta has now, newest first, with the ad account. The app has one `Campaign` for each, with its name, active while it runs. A list that Meta sent before a change made in the app doesn't undo it | 2 |
| 7 | People who came from an ad that the app hadn't seen yet, by its id or its `utm_campaign` | The app sees its campaign | Their requests belong to it, also those that wait for review, and so do they if they first came with that request. Each of these is audited. A link that says it is from Meta leaves a campaign of our own page for it. One that says it is from elsewhere never counts for an ad | 2 |
| 8 | The link of an ad names its campaign by Meta's id, or by `utm_campaign` | Someone writes on our page, also after the ad was paused | The lead belongs to the ad's campaign | 2 |
| 9 | A name, an objective and a daily budget | Staff create a campaign | Meta has it, paused, and it is audited with its values. The same request again makes nothing new, whenever it comes | 2 |
| 10 | A campaign | Staff change its name or budget, pause it or resume it | Only what is different is sent, and it is audited with the old and the new value. A campaign keeps the kind of budget it has | 2 |
| 11 | A campaign that someone changed since the page was read, in Ads Manager too, or is changing right now | Staff change it | The page gets a 409 and nothing is sent, unless Meta has all of it already. People who come from the ad meanwhile don't wait. Meta has no writes that depend on what was read, so a change in Ads Manager in the instant between the app's read and its write isn't noticed: only the values that staff change are sent, and the last one wins | 2 |
| 12 | Meta doesn't answer a new campaign or a change | Staff send the same again | The first time the result is said to be unknown (503) and audited as such. The second time confirms it without doing it twice, and says that a campaign exists even when Meta can't be read then. A change that Meta turns out to have made is audited as confirmed, also when the list shows it, whatever else was changed or refused meanwhile | 2 |
| 13 | Meta refuses, asks to wait, no longer allows the connection, doesn't have the campaign, or can't be reached | Staff read, create or change | Nothing was done, and they are told why: beside the value Meta blames and in Meta's words when it has them | 2 |
| 14 | Wrong values, a value that can't be set or changed, nothing to change, or nobody signed in | Anything is asked | Nothing reaches Meta | 2 |

## Checkpoints

1. `tee-54/1-ads-client`: the client for Meta's Marketing API, and its stand-in for development and tests (logic)
2. `tee-54/2-campaign-writes`: list, create and change campaigns, with audit (logic)
3. `tee-54/3-campaign-forms`: the same on the Campanhas page (UI)

## Out of scope and open questions

- Ad sets, ads, images and audiences: Ads Manager.
- Spend, reach and clicks on the page are TEE-55.
- Nothing was tried with Meta itself: that needs a token and a test ad account from the clinic.
- Every staff member may create, change and resume campaigns, as RF-28 says ("staff can"). Limiting it to the administration would be one line per endpoint.
