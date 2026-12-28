# Meta permissions and review handoff

TEE-50 documentation checkpoint, checked against the linked official references
on 28 December 2026. This is a requirements note, not evidence that every permission,
business verification or production review has been granted to the deployed app.
Use the [deployment runbook](meta-deployment.md) for environment variables,
account provisioning and callbacks. Do not copy tokens or real account data here.

## Routes and permission scope

| Capability | Permission and asset checks | Boundary |
| --- | --- | --- |
| WhatsApp messages | `whatsapp_business_messaging` for the authorized business number; `whatsapp_business_management` for account/number/template management. | Management permission does not certify template approval. `business_management` is only relevant when the chosen operation also accesses business-portfolio assets. |
| Messenger | An authorized Page token and a person/system user with the necessary Page messaging task; `pages_messaging` for messaging. Check `pages_manage_metadata` for subscription management. | Additional permissions depend on the exact endpoint: Meta's remote Page-conversations read also lists `pages_read_engagement`. Our stored inbox does not import provider history. |
| Instagram, implemented Facebook/Page route | Linked professional Instagram account, authorized Page token and the route's `instagram_basic`, `instagram_manage_messages` and `pages_manage_metadata` permissions. | Check the linked Page/account and any required business verification. This code does not implement Instagram Login as an interchangeable token route. |

These are route/operation checks, not a request for every permission in all cases.
The operator must inspect the selected product/use case and granted permissions in
the App Dashboard. An app role, account task, token scope, webhook subscription and
the dashboard's own staff session are distinct controls.

Sources: [Meta's WhatsApp Cloud API collection](https://www.postman.com/meta/whatsapp-business-platform/collection/wlk6lh4/whatsapp-cloud-api),
[WhatsApp review permissions](https://developers.facebook.com/docs/whatsapp/solution-providers/app-review/sample-submission),
[Page subscriptions](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/webhooks-for-pages/)
and [Page conversations](https://developers.facebook.com/docs/graph-api/reference/page/conversations/).

## App review, verification and timing

Role-only development testing does not establish access for non-role users.
Meta distinguishes Standard and Advanced permission access; outside the app-role
test scope, determine the Advanced Access and business/technology-provider
verification required by the actual use case. Do not label a sandbox demonstration
as clinic production authorization. See the [access-level FAQ](https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/data-handling-questions/faqs)
and [App Review introduction](https://developers.facebook.com/docs/resp-plat-initiatives/app-review/introduction/).

Prepare an accessible test deployment, fictional test records, clear reproduction
steps and screen recordings demonstrating each requested permission. Provide the
privacy/data-handling information requested by the app's submission flow. Confirm
asset ownership and verification requirements in its dashboard; do not request
unimplemented permissions to satisfy a checklist.

The linked review introduction describes processing as usually under one week,
often 2-3 days, with possible longer waits. This is indicative guidance, not an SLA
or project deadline. Record submission date, requested permissions, status and
resubmission requests in TEE-50. Actual approval time and verification remain
external milestones; never invent a completed review or promised approval date.

## Marketing API requirements, not a Messaging feature

Read-only advertising reports use `ads_read`; campaign creation/editing, pause and
budget operations require `ads_management` and suitable ad-account authority.
Managing other parties' ad accounts requires the appropriate Advanced permission
access. Marketing API Access Tier is a separate feature/limit concept; confirm the
current Limited/Full tier and qualification in the dashboard. Business verification
may also be required. See [Marketing API authorization](https://developers.facebook.com/documentation/ads-commerce/marketing-api/get-started/authorization).

This note researches RF-28/RF-29 prerequisites only. It adds no advertising calls,
spend, campaign editing, permissions or production deployment. TEE-53/32 and TEE-54
retain their separate implementation and ownership boundaries.

## WhatsApp coexistence and migration limits

An existing WhatsApp Business App number can coexist with Cloud API through Meta's
eligible Embedded Signup route. It requires the supported provider/onboarding
setup and additional history/contact/echo event handling. It is not enabled merely
by configuring this project's access token. Feature/device restrictions apply;
check [Meta's current coexistence guide](https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/onboarding-business-app-users/)
before migrating any number. The guide distinguishes Business App usage from Cloud
API windows and charges.

This application does not implement Embedded Signup, historical synchronization,
group-history import or complete mirroring of Business App sends. Its persisted
history consists of supported events accepted by this module and its own sends.
Do not deregister, migrate or reconnect the clinic number as a test of this note.

## Acceptance evidence and remaining approval

The PM's operational success report was supplied by the responsible developer on
28 December. Record that as an attributed report, not a test independently run by
the implementation agent. For final acceptance, link a sanitized record of the
tested revision/environment, authorized test-account role, inbound/reply result
for each channel, and the delivery/failure or reply-window events actually tested.
Record unsupported or untested cases explicitly. Appointment-worker, cancellation,
opt-out and duplicate-prevention tests retain their separate evidence.

No credentials, personal numbers, patient content or raw webhook bodies belong in
the PR or Linear. Approval/merge of the delivery, this note's review, and any
outstanding account-level review/verification remain separate decisions.
