# TEE-18: Shared inbox reads

Linear: https://linear.app/sumcap/issue/TEE-18 · Owner: Yel (Java draft, PRs #26–#28), rebuilt on the Django foundation · Status: approved

## References

- Behavior: RF-12, RF-13; [data-model.md](../../docs/engineering/data-model.md) (`Conversation`, `Message`); `frontend-preview/#mensagens` for the fields the screen needs.
- Foundation: [ADR 0001](../../docs/engineering/adr/0001-backend-stack.md) fixes page-number pagination (`page`, `page_size`). The Java draft's opaque cursors are dropped by that decision.
- Writes that feed these reads: [TEE-17](TEE-17-whatsapp-webhooks.md) (inbound and statuses), [TEE-8](TEE-8-contact-identities.md) (links).

## Acceptance criteria

- [ ] Staff list conversations across WhatsApp, Instagram and Messenger in one provider-neutral shape, filtered by state, provider and unread with AND semantics.
- [ ] The order is deterministic: most recent activity first, then id. Conversations without activity come last.
- [ ] Each row carries a safe display name: the linked contact's name, else the provider name, else "Contacto sem nome". It also carries link state, unread count, waiting-on, assignment and a last-message preview (at most 120 characters, with direction and delivery state). Unlinked and review rows never expose a candidate contact.
- [ ] History is paginated newest first. Text is returned as data, never interpreted. Unsupported content shows "Mensagem não suportada", and media shows its caption or "Multimédia" with only the media type, never the provider's media ID.
- [ ] An unknown conversation is 404 in the shared error format, and every read requires sign-in.
- [ ] Opening a conversation clears its shared unread count (idempotent), and the sidebar badge counts open conversations with something unread.
- [ ] The web app has one typed data boundary for the provider-neutral inbox list, selected-conversation history and unread badge. It sends only explicitly selected filters and never requests history before a conversation is selected.
- [ ] A new outbound reply is admitted only for the conversation's current assignee; an unassigned conversation must be claimed first. The staff member who admitted a request can safely retrieve its same-key result after reassignment, while another staff member cannot reuse that request key.
- [ ] The inbox clearly shows whether a conversation is unassigned, assigned to the signed-in staff member or assigned to another team member. Staff can claim or release through the versioned assignment endpoints; only the current assignee can compose a reply.
- [ ] Each inbox row exposes its local `channel_identity` UUID and current `identity_version` so
  existing link/unlink commands can be used without guessing IDs or retrieving candidate contacts.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Open conversations with different, equal and no activity times, plus an archived one | Staff list the inbox | Newest first, ties by id, no-activity last, archived absent | 1 |
| 2 | Conversations on two providers, read and unread | Staff filter WhatsApp and unread | Only the conversations matching both | 1 |
| 3 | No matches | Staff list | 200 with an empty page | 1 |
| 4 | Unnamed, provider-named and linked identities with long and unsupported last messages | Staff list | Fallback, provider and contact names; a 120-character preview; the placeholder; contact only when linked | 1 |
| 5 | A conversation with no messages | Staff list | `last_message` and `last_message_at` are null | 1 |
| 6 | Script-shaped text, media without caption and unsupported content | Staff open the history | Newest first; text unchanged; "Multimédia" with `image`, no media ID; the placeholder | 1 |
| 7 | An unknown conversation ID | Staff open the history | 404 `not_found` | 1 |
| 8 | Three messages and a page size of 2 | Staff page the history | Count 3, two rows, a next link; an out-of-range page is 404 | 1 |
| 9 | Unread conversations, one archived | Staff check the badge, then open one twice | The badge counts 2, then 1; both opens are 200 with unread 0 and the preview | 1 |
| 10 | Signed out | Badge, history or mark-read is requested | 401 | 1 |
| 11 | Staff opens the messages route with a WhatsApp/unread/page filter | The data client loads the inbox | Only the selected filters are sent and its cache key cannot collide with another provider | 4 |
| 12 | Staff selects a conversation and requests a later page | The data client loads history | It calls that conversation's history endpoint with the requested pagination | 4 |
| 13 | No conversation is selected | The messages route mounts | No history request is sent | 4 |
| 14 | The inbox page and badge are both visible | The data client loads the badge | It uses the separate server-authoritative unread endpoint | 4 |
| 15 | An unassigned conversation, an assigned conversation and an already admitted request | Staff start or repeat a reply | Only the current assignee may start a new reply; the original actor alone may retrieve the admitted same-key result after reassignment | 7 |
| 16 | An unassigned, self-assigned and other-assigned conversation, including a stale assignment version | Staff view, claim or release it | Ownership state is explicit; the correct version is sent; non-owners cannot compose; stale state is refreshed without discarding the draft | 8 |
| 17 | A reply is accepted but the browser loses its response | Staff confirms the unresolved attempt | The original immutable request key and body are reused; no new attempt is created | 9 |
| 18 | Staff has more than one page of fictional conversations | Staff filters by channel, state or unread status and changes page | Filters are combined by the API, filter changes reset to page one, and only the requested page is shown | 10 |
| 19 | A signed fictional WhatsApp inbound event reaches the mock worker | Staff lists, claims and replies through the shared inbox, then the provider retries the event | The persisted conversation and history are visible through the staff API, the fake provider records one reply, and the replay creates no duplicate inbound message | 11 |
| 20 | An unlinked identity and an existing fictional contact | Staff uses identity metadata from the inbox to link, retry a stale version and unlink | Version changes are visible, stale writes conflict, names refresh and history IDs stay unchanged | 12 |
| 21 | Inbox and history pages cached under different filters | The typed link/unlink command succeeds or conflicts | Correct identity/version is sent once; all messaging pages are invalidated, errors remain visible and unrelated cache is unchanged | 13 |

## Checkpoints

1. `tee-18/1-inbox-reads`: inbox list, history, previews, unread badge and mark-read (logic)
2. `tee-18/4-inbox-data-client`: typed inbox list, history and unread queries (logic)
3. `tee-18/5-conversation-list`: provider-neutral conversation list using the preview's layout (UI)
4. `tee-18/6-message-history`: selected history and pagination using the preview's chat pane (UI)
5. `tee-18/7-safe-replies`: reply and read interactions with honest states (UI)
6. `tee-18/8-assignment-contract`: atomic self-claim and self-release writes, assignment version, audit record and concurrent-claim tests (logic)
7. `tee-18/9-enforce-reply-ownership`: server-side admission makes the current assignee the only staff member who can start a reply; an already admitted same-actor retry remains safe (logic)
8. `tee-18/10-assignment-controls`: assignment state, claim/release controls and reply ownership guidance (UI)
9. `tee-18/11-stable-reply-attempts`: recover one unresolved reply without creating a second send (UI)
10. `tee-18/12-inbox-navigation`: provider, state and unread filters plus inbox pagination (UI)
11. `tee-18/13-integrated-proof`: persisted mock-provider proof through the inbox (UI)
12. `tee-18/14-identity-link-metadata`: expose current identity ID/version for existing link commands (logic)
13. `tee-18/15-identity-link-client`: typed link/unlink mutations and consistent messaging cache refresh (logic)

## Out of scope and open questions

- The visual design is taken from `frontend-preview/#mensagens`; this issue does not redesign the global application shell or other routes.
- Provider connections remain mock-only. WhatsApp, Instagram and Messenger real credentials and callbacks are not part of these checkpoints.
- An unresolved browser-side attempt exists only while this view is open. Reloading deliberately does not retain message bodies in browser storage; staff must inspect the persisted history before deciding any later action, and the app never auto-resends it.

## Checkpoint21 — Outbound attempt lifetime (R4 follow-up)

Register each immutable conversation/body/request-key before HTTP admission in the
stable inbox owner. Replacing the selected row or returning an empty filtered page
cannot lose pending or unknown attempts, even if the response arrives after the
history component unmounts. Reopening its conversation restores the original text
in a locked composer. A server response with PENDING/UNKNOWN also retains the same
intent; only explicit same-input confirmation is allowed, never automatic retry.
Definitive failure/refusal stays visible and permits a deliberate new send.

Keep simultaneous conversations independent. A pending attempt blocks another
submission for that conversation; a retry cannot substitute body/key. Show a short
inbox-level unresolved count even if the affected row is not on the current page.
Clear a successful draft only in its original conversation; never clear another
conversation's text. State lives in memory until leaving Messaging/reloading, not
browser storage. No backend/provider/design changes.

Tests: pending/lost-before/lost-after/serverUNKNOWN × replaced/empty sidebar, plus
parallel conversations, duplicate-submit guard and immutable retry. Existing reply,
assignment, contact and appointment handling suites remain required.
- Self-claim/release use the assignment endpoints; administrative reassignment and archive writes
  remain outside these checkpoints. Full contact-selection UI depends on the contacts search API,
  which still raises `NotImplementedError` in the current contacts module.
