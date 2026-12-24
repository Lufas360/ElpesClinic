# Meta ads connection

The Campanhas page reads and changes ad campaigns through the `AdsProvider` interface (`backend/apps/integrations/ads.py`). Development uses an in-memory stand-in with invented campaigns and numbers. With `INTEGRATIONS=live` it is Meta's Marketing API (`meta_ads.py`).

## What it needs

1. A Meta app with the Marketing API, and a system user of the clinic's business portfolio that may manage the ad account. Its token needs `ads_read` and `ads_management`, for which standard access is enough when an app manages only its own ad account ([authorization](https://developers.facebook.com/documentation/ads-commerce/marketing-api/get-started/authorization)). The same page calls the "Limited" tier of the Marketing API, where every app starts, for development only: ask Meta for more before relying on it.
2. In the server's secret store, never in code, issues or screenshots:
   - `MARKETING_API_TOKEN`: that token.
   - `META_AD_ACCOUNT_ID`: the digits after `act=` in the address of Ads Manager.
   - `MARKETING_API_VERSION`: `v27.0`. Meta promises each version for at least 90 days after the next one comes out. After that the page says that the connection isn't set up, and the fix is a newer version here, once its changes were read.
3. `INTEGRATIONS=live`, which also turns on Google Calendar and messaging.

## What it does

- Reads the account, its campaigns that aren't archived or deleted, and spend, reach and link clicks per campaign for a period.
- Creates a campaign, always paused, with a name, an objective and a daily budget for the whole campaign. A repeated request returns the first one, because Meta remembers the key of a request for seven days ([idempotent requests](https://developers.facebook.com/documentation/ads-commerce/marketing-api/idempotent-requests)). After that it would make a second campaign, so a request older than six days isn't sent again.
- Changes the name, the budget, and whether the campaign is active. It sends only what changed and then reads the campaign again, so what is shown is what Meta has.

It doesn't create ad sets, ads or images. A campaign without them shows nothing to anyone, so staff finish it in Ads Manager. Campaigns of another ad account that the token can see are neither shown nor changed.

Amounts are in cents of the account's currency. Days follow the account's own time zone, which should be Lisbon. Reach counts people and is never added up. Meta corrects its numbers for up to 28 days.

## When Meta refuses

| Meta's code | The app says |
| --- | --- |
| 190, 102, 10, 3, 200–299 | The connection has to be authorized again |
| 4, 17, 32, 613, 80000, 80003, 80004, or HTTP 429 | Too many requests, nothing was changed, try again in a few minutes |
| 1, 2, 341, or HTTP 5xx | Meta didn't answer; the result isn't known yet |
| Subcode 1504018 | The same: the numbers weren't ready in time |
| Subcodes 33 and 1487566 | The campaign is no longer there. For the account itself: the connection isn't set up |
| 2635 | The API version is retired |
| Any other | Meta's own sentence for people, in Portuguese, beside the value it blames |

The page on idempotent requests leaves room for an error about a new campaign that was made all the same: it would show in the list, paused.

An app with limited access has 60 points per 5 minutes; a read costs one and a write three.

## What was checked

Only fictional answers in the shape that Meta documents. No token or ad account of the clinic was used. Before going live, create, edit, pause and set the budget of a campaign in a sandbox ad account, which delivers nothing and spends nothing ([best practices](https://developers.facebook.com/docs/marketing-api/best-practices/), under Testing). Its numbers stay at zero, so spend and reach can only be checked with an account that has run ads. Every other account is real, whatever the access level: a campaign made active there can spend money once it has ads.

References: [campaigns](https://developers.facebook.com/docs/marketing-api/reference/ad-campaign-group/), [errors](https://developers.facebook.com/docs/marketing-api/error-reference/), [rate limits](https://developers.facebook.com/docs/graph-api/overview/rate-limiting/), [versions](https://developers.facebook.com/docs/marketing-api/versions/).
