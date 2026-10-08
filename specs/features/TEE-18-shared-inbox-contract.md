# TEE-18: Shared inbox integration contract

Linear: https://linear.app/sumcap/issue/TEE-18 · Owner: unassigned · Status: approved

## References

- UI contract for later work: `frontend-preview/#mensagens`,
  [design.md](../../design.md), and [components](../../docs/design/components.md).
- Behavior: MSG-02 in [linear-tasks.md](../../docs/internal/linear-tasks.md),
  [TEE-8 contact identities](TEE-8-contact-identities.md), and
  [TEE-17 messaging provider proof](TEE-17-whatsapp-provider-proof.md).
- Dependencies: TEE-8 contact/identity rules and TEE-17 checkpoints 1–5. The production HTTP,
  authentication, database, and React adapters arrive through their foundation issues.

## Acceptance criteria

- [ ] Expose one provider-neutral conversation and history contract for WhatsApp, Instagram, and
  Messenger without leaking provider payload shapes.
- [ ] Represent linked, unlinked, and needs-review identities without automatically merging contacts
  or moving conversation history.
- [ ] Provide deterministic cursor-paginated conversation and message queries scoped to one clinic
  and staff access context.
- [ ] Include channel, safe display name, link state, unread count, pending reply, assignment, last
  message, delivery state, and UTC activity time needed by the future inbox UI.
- [ ] Publish stable OpenAPI reads for the conversation list and conversation history, including
  closed schemas, filters, empty pages, limits, and safe error codes.
- [ ] Keep message content inert, previews bounded, unsupported content replaced, and missing versus
  inaccessible conversations indistinguishable at the API boundary.
- [ ] Prove through a mock-backed facade that read, receive, send, idempotency, status reconciliation,
  self-echo deduplication, and provider disconnection use the same frontend contract.
- [ ] Keep framework, database, production authentication, real Meta connectivity, and visual UI out
  of this logic-only stack so future adapters can be added without changing the contract.

## Contract boundaries

- Conversation identity is application-owned and remains stable when a channel identity is linked,
  unlinked, or relinked. A namespace includes provider, channel, and clinic connection.
- A linked projection may expose its approved contact summary. Unlinked and needs-review projections
  never expose a candidate contact and use a safe Portuguese fallback when no provider display name
  exists.
- Conversation ordering is deterministic by `(lastActivityAt DESC, conversationId DESC)`. History is
  deterministic by `(providerOccurredAt/serverReceivedAt ASC, messageId ASC)`.
- A page cursor is an opaque server value bound by its adapter to access scope, filters, ordering, and
  snapshot/watermark. Clients must not construct or interpret it.
- `pendingReply`, staff unread state, assignment, and provider delivery status are independent.
  Failed, pending, or ambiguous outbound attempts do not masquerade as a confirmed reply.
- The history response contains the authorized conversation header so the two approved GET routes
  cover both list and detail without a third endpoint.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | A linked channel identity | Its conversation is projected | The approved contact ID/name and `LINKED` state are exposed without provider address data | 1 |
| 2 | An unlinked or needs-review identity | Its conversation is projected | No candidate contact is exposed and a safe display fallback remains available | 1 |
| 3 | Equal participant IDs in different provider/channel/connection namespaces | Conversations are compared | They remain distinct and cannot collide | 1 |
| 4 | A conversation with no messages | Its summary is built | Preview and last activity are absent rather than invented | 1 |
| 5 | Unread, pending reply, assignment, and provider status differ | A summary is built | Each state remains independent and immutable | 1 |
| 6 | A page has more or fewer results | It is constructed | `nextCursor` and `hasMore` are consistent; limits and opaque cursors are validated | 1 |
| 7 | Conversations share the same activity instant | They are listed | The conversation-ID tie-breaker produces a stable order | 1 |
| 8 | A scoped list request has channel, unread, pending, or assignment filters | Filters are combined | They use AND semantics and return a bounded cursor page | 2 |
| 9 | No conversations match | The list endpoint is called | It returns `200` with an empty page and no invented records | 2 |
| 10 | A conversation history is requested | The endpoint returns a page | It includes the authorized header and messages in deterministic chronological order | 2 |
| 11 | Limits, IDs, query parameters, or cursor values are invalid or conflicting | The API validates the request | It returns a stable safe `400` without lookup or internal detail | 2 |
| 12 | A conversation is missing or outside the access scope | History is requested | Both cases return the same safe `404` and expose no header or messages | 2 |
| 13 | A cursor is unknown, tampered, expired, or reused with another scope/filter | It is submitted | It is rejected with one safe cursor error and no token echo | 2 |
| 14 | Conversation/message schemas and examples are inspected | The OpenAPI is validated | Objects are closed, enums/timestamps/nullability are explicit, previews are bounded, and examples are fictional | 2 |
| 15 | A mock inbound message arrives for a new participant | The facade processes it | One unlinked conversation and one history item become visible through the read contract | 3 |
| 16 | The same outbound command/idempotency key repeats | It is sent through the facade | One message/result is reused and appears once in history and the list preview | 3 |
| 17 | The same key is reused for different content or conversation | It is sent | A conflict is returned and no second provider attempt or message occurs | 3 |
| 18 | The provider rejects, disconnects, or times out | Staff sends a reply | The actionable failure/unknown state is visible and no false success or blind resend occurs | 3 |
| 19 | Later delivery/read/failure events, duplicates, or a self-echo arrive | The facade reconciles them | One message advances monotonically without duplication or regression | 3 |
| 20 | A linked identity changes contact association | The projection refreshes | The conversation/history IDs stay unchanged while the approved contact summary changes | 3 |
| 21 | Injection-shaped text or unsupported raw content arrives | It is read through the facade | Text remains inert; unsupported metadata is replaced by the fixed safe placeholder | 3 |
| 22 | The provider is disconnected | Existing history is read | Reads still work, while unsupported sends fail before provider invocation | 3 |

## Checkpoints

1. `tee-18/1-inbox-query-model` — conversation/message projections, scoped query ports, opaque pages (logic)
2. `tee-18/2-inbox-read-contract` — list/history OpenAPI, filters, cursors, and safe errors (logic)
3. `tee-18/3-mock-inbox-facade` — mock read/send/receive/status integration contract (logic)

## Out of scope and open questions

- No visual inbox, React data client, CSS, responsive behavior, or G2 screenshots; those wait for the
  web-app and design foundations. This stack makes their API contract ready.
- No production controller framework, database schema/queries, authentication session, secret,
  queue, cache, logging backend, or real provider network call.
- No automatic contact merge. Link mutations continue to use the authorized TEE-8 service; this
  issue only proves that accepted link changes refresh projections without moving history.
- Assignment/read-state mutation endpoints and multi-user unread storage remain later MSG-02 UI and
  backend work; the read contract reserves their normalized fields now.
- Status events that cannot yet be correlated are deferred to the production reconciliation adapter;
  they must not be silently treated as successful sends.
- Email, media rendering, file downloads, groups, calls, reactions, AI, billing, clinical records,
  and Newsoft integration remain out of scope.
