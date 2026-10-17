# Messaging module: current integration guide

## Status and boundary

The Django module in `backend/apps/messaging/` is the authoritative shared-inbox implementation.
It persists conversations, identities, messages, delivery events and signed webhook deliveries in
the project database. The frontend contract is generated from the signed-in staff schema at
`GET /api/v1/schema`; the browsable version is `GET /api/v1/docs`.

This module has **no frontend changes** in this checkpoint. A frontend can consume the routes
below later without provider-specific payloads. The old `messaging/` Java directory is a retained
prototype, not a service to run or integrate.

## Implemented staff API

All routes below are relative to `/api/v1/` and require the normal staff authentication, except
the Meta callback. Pagination uses the project-wide `page` and `page_size` parameters.

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `conversations` | List persisted open/archived conversations; optionally filter by `provider` and `unread_only`. |
| `GET` | `conversations/unread` | Return the number of open conversations with unread messages. |
| `GET` | `conversations/{conversation_id}/messages` | Return newest-first persisted message history. |
| `POST` | `conversations/{conversation_id}/messages` | Send a text reply with `body` and one UUID `client_request_key`. |
| `POST` | `conversations/{conversation_id}/read` | Mark read only when the submitted `unread_revision` is current. |
| `GET` | `channel-identities/review` | List identities awaiting a staff contact-link decision. |
| `POST` | `channel-identities/{identity_id}/link` | Link or relink an identity with a contact UUID and current `version`. |
| `POST` | `channel-identities/{identity_id}/unlink` | Remove a link with the current `version`. |
| `POST` | `messages/{message_id}/classify` | Classify one inbound reply against its linked contact's appointment. |
| `GET`, `POST` | `webhooks/meta/{whatsapp|instagram|messenger|leadgen}` | Meta subscription handshake and signed delivery intake. |

The generated schema, not this summary, is the machine-readable contract. It must be regenerated,
not committed, when the API changes.

## Persistence and safety behaviour

- A conversation belongs to one provider-scoped `ChannelIdentity`. An identity is keyed by its
  channel account and stable external ID, never by a mutable display name.
- A new WhatsApp sender remains `UNLINKED`, or becomes `NEEDS_REVIEW` when its number matches a
  local contact candidate. Nothing is linked automatically. Staff can link several identities
  (for example, two telephone numbers) to the same contact; message history stays in place.
- Inbound messages increment `unread_count` and `unread_revision`. A stale read request is
  rejected instead of clearing a newer message.
- An outbound send is idempotent by `client_request_key`. A provider timeout or interrupted
  dispatch becomes `UNKNOWN`; it is never automatically resent. A later confirmed provider
  result may reconcile that same record.
- Reply classification accepts only an inbound message, a linked identity and an appointment for
  that linked contact. It audits the message-only classification and does not change the calendar,
  appointment or notification jobs. A relink that would make an existing classification invalid is
  refused.
- The webhook stores only deliveries whose signature validates against the raw request body, and
  deduplicates replayed payloads before projecting them into the inbox.

## Provider status

| Provider | Current capability | Not included |
| --- | --- | --- |
| WhatsApp | Simulated inbound, outbound and status events through the shared database flow. | A live Cloud API client, approved assets, credentials and deployment verification. |
| Instagram | Its signed callback path can retain a delivery for later work. | Parser, inbox projection, reply adapter, OAuth, App Review and live webhook/send/history calls. |
| Messenger | Its signed callback path can retain a delivery for later work. | Parser, inbox projection, reply adapter, Page permissions and live webhook/send/history calls. |
| Email / SMS | Reserved extension point only. | SMTP/SMS adapters, configuration and product approval. |

`INTEGRATIONS=fake` selects the WhatsApp simulation used by development and tests. A live setting
can start the backend, but any use of a live messaging adapter intentionally fails because no real
Meta provider client has been built. Never report a channel as connected merely because the mock
flow passes.

## What a future live connection needs

An approved live-provider checkpoint must provide the authorized Meta asset and account owner,
secret-store configuration, a reviewed HTTP client with timeouts and reconciliation, public HTTPS
callback configuration, signature verification, provider-approved test traffic and operational
ownership for token rotation and failures. It must not reuse mock data or silently enable a live
provider.

The existing `messenger-mock-connection.md` records Messenger-specific mock limits. Personal
planning drafts in this directory are not API contracts; this guide and the generated Django schema
supersede any conflicting route list.
