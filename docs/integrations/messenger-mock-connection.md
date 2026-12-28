# Messenger mock connection notes

> Historical mock checkpoint note. Later local checkpoints added a Meta HTTP
> client; see [the messaging handoff](messaging-handoff.md) for current status.
> The mock observations below do not demonstrate a live connection.

## Current status

The Messenger integration is a local `MOCK_ONLY` adapter. It has no Meta access token, Page ID,
OAuth flow, webhook subscription, network client or official validation. It must not be presented
as a live Messenger connection.

The adapter accepts the deliberately small fictional Page webhook shape used by the backend tests.
It projects a received text into the shared inbox only when the payload recipient matches the Page
identified by the event entry. The stable participant key is scoped to that Page, so matching names
on different Pages never share an identity or conversation.

## Local behavior delivered

- A configured active Messenger Page and participant produce one local conversation and ordered
  history through the existing `/api/v1/conversations` and
  `/api/v1/conversations/{conversation_id}/messages` routes.
- A staff reply uses the existing `POST /api/v1/conversations/{conversation_id}/messages` route;
  clients cannot select another Page or participant.
- Text replies are simulated only after a qualifying inbound from that same Page and participant,
  within the inclusive 24-hour reply window.
- Missing/revoked Page permission, a missing selected Page or expired reply window records a stable
  failed text-reply result and creates no mock send. Non-text actions are outside the current public
  message endpoint and the adapter rejects them before a mock send or message is created.
- An inactive local channel account blocks a reply before the adapter is selected. A technical
  timeout is recorded as `UNKNOWN` and is not blindly resent; the same request key returns the
  recorded result.
- Incoming duplicate events and outbound self-echoes do not create duplicate history rows.

## Manual local verification performed

Using the development server and only fictional records, the existing API was exercised with an
active mock Messenger conversation. A valid reply returned `SENT`; submitting the same request key
returned the same local message; an expired conversation returned `FAILED` with
`messenger_reply_window_expired`. The history endpoint showed the sent message, and the database
contained one sent and one failed result before all temporary test records were removed.

## Requirements before an official Meta connection

The following work is intentionally not implemented here and needs a separately approved issue:

1. Assign an authorized business owner for the Meta app and the Facebook Page.
2. Create or select the Meta app, add the Messenger product and obtain any Page permissions,
   review approvals and access required by Meta at that time.
3. Store credentials only in the deployment secret store/environment; never in the database,
   source code, fixtures, screenshots or this document.
4. Replace the mock adapter with a reviewed live provider client that has explicit HTTP timeouts,
   safe request logging and a provider-side reconciliation strategy for ambiguous outcomes.
5. Expose a public HTTPS callback, configure the Meta verification challenge and subscribe only to
   approved Page messaging events. Preserve raw-body signature verification before parsing.
6. Use a Meta-authorized test Page and fictional test participant first. Verify inbound delivery,
   one permitted reply, a delivery status event, duplicate event handling and expiry handling.
7. Add operational ownership for token rotation, Page permission revocation, webhook failures,
   monitoring, retention and incident response before production use.

## Boundaries

This work does not change the frontend, authentication, contacts, campaigns, email or SMS. Existing
local history remains available if a Page is later disconnected, but the mock cannot import historical
Messenger content and does not claim that a future official provider will provide complete history.
