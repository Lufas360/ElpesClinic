# Messaging module

This module is the Java foundation for the Elpes Clinic shared inbox. It keeps the application
contract independent from Meta payloads and from the final database implementation.

## What is implemented

- A normalized message model for WhatsApp, Instagram and Facebook Messenger.
- Text send commands resolved through a provider-neutral `MessagingProvider` port.
- Idempotent outbound behavior and honest pending, accepted, failed and unknown outcomes.
- WhatsApp webhook signature verification, strict payload parsing and duplicate-safe inbound storage.
- Conversation lists and chronological history with opaque cursor pagination.
- Linked, unlinked and needs-review channel identities without automatic contact merging.
- Provider connection health, capability reporting and safe API errors.
- A mock provider and a development-only JSON store for local tests.
- An OpenAPI contract for future Java HTTP, Python and frontend adapters.

All automated module tests use fictional data. No Meta secret, clinic account or real contact is
stored in the repository.

## Application calls

The canonical machine-readable contract is
[`src/main/resources/openapi.json`](src/main/resources/openapi.json). The current application routes
are:

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Return a safe service-health result. |
| `GET` | `/openapi.json` | Return the messaging API contract. |
| `GET` | `/api/v1/provider/status` | List configured connections and their capabilities. |
| `GET` | `/api/v1/conversations` | List authorized conversations with filters and cursor pagination. |
| `GET` | `/api/v1/conversations/{conversationId}/messages` | Return the authorized conversation header and paginated history. |
| `POST` | `/api/v1/conversations/{conversationId}/messages` | Submit a text reply with an idempotency key. |

Example send body:

```json
{
  "text": "Fictional appointment question",
  "idempotencyKey": "request-fictional"
}
```

The Java handlers validate these requests, but this repository does not yet include a production
HTTP server. A future HTTP adapter must bind the routes to `MessagingApi` and `InboxReadApi`, resolve
the authenticated clinic/staff scope on the server and apply the OpenAPI response shapes.

`MessagingApi` also has development-only simulation handlers for mock inbound, delivery, rejection
and timeout scenarios. They are intentionally absent from the public OpenAPI contract and return
`404` outside a development environment using the mock provider.

## Contact association

A provider participant is stored as a channel identity in the namespace
`(provider, channel, connectionId, externalParticipantId)`. It may be:

- `UNLINKED`: the conversation remains usable without an internal contact;
- `NEEDS_REVIEW`: one or more internal contact candidates require confirmation;
- `LINKED`: the identity references one approved project `contactId`.

Several channel identities, such as two WhatsApp numbers and one Instagram account, may reference
the same contact. Linking changes the displayed contact summary; it does not move or duplicate the
conversation history. Relinking requires authorization, version checking and an audit record.

Contact association does not rely on a WhatsApp address-book API. Candidate lookup and confirmed
links must come from the project's contact database. Importing a user's WhatsApp contacts or
pre-connection message history is not assumed or implemented.

## Support status

| Capability | Status |
| --- | --- |
| Normalized text receive/send flow | Implemented and tested with the mock provider. |
| WhatsApp inbound webhook validation and normalization | Implemented and tested locally. |
| Conversation list, history and contact-link projections | Implemented and tested locally. |
| Live WhatsApp Cloud API network send/receive | Not verified; requires an authorized Meta account, assets, credentials and HTTP deployment. |
| Instagram and Messenger network adapters | Contract-ready, but not implemented or verified. |
| Media, templates and read receipts | Reserved as provider capabilities; not implemented end to end. |
| WhatsApp contact-directory or old-history import | Not implemented and not required by the current design. |
| Email and SMS | Future extensions only; not current supported channels. |

The mock provider proves the application flow, not Meta connectivity. Production status must never
be reported as connected until the provider confirms it.

## Extension points

To add another approved channel such as email or SMS:

1. Add and validate the channel in the domain and OpenAPI enums.
2. Implement `MessagingProvider` for its outbound transport.
3. Normalize inbound events into the existing `ProviderEvent` and `Message` types.
4. Declare only capabilities that the adapter actually implements.
5. Add the production persistence and connection configuration for that channel.
6. Prove idempotency, authorization, failure reconciliation and history behavior with tests.

The shared conversation and frontend contracts can remain stable, but email and SMS still require
explicit product approval and channel-specific adapters. They are not automatically enabled by the
current implementation.

## Remaining production adapters

- Java HTTP server/routing and authentication integration.
- Project-database repositories and transaction boundaries.
- Live Meta WhatsApp adapter and authorized webhook configuration.
- Frontend API client using the OpenAPI contract.
- Instagram and Messenger provider adapters.
- Production connection and troubleshooting runbook.

Run the module verification from the repository root:

```sh
mvn -q -f messaging/pom.xml verify
```
