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

## Checkpoints

1. `tee-18/1-inbox-reads`: inbox list, history, previews, unread badge and mark-read (logic)
2. `tee-18/4-inbox-data-client`: typed inbox list, history and unread queries (logic)
3. `tee-18/5-conversation-list`: provider-neutral conversation list using the preview's layout (UI)
4. `tee-18/6-message-history`: selected history and pagination using the preview's chat pane (UI)
5. `tee-18/7-safe-replies`: reply and read interactions with honest states (UI)
6. `tee-18/8-assignment-contract`: scoped assignment write contract (logic)
7. `tee-18/9-contact-actions`: identity-review actions within the messages module (UI)
8. `tee-18/10-integrated-proof`: persisted mock-provider proof through the inbox (UI)

## Out of scope and open questions

- The visual design is taken from `frontend-preview/#mensagens`; this issue does not redesign the global application shell or other routes.
- Provider connections remain mock-only. WhatsApp, Instagram and Messenger real credentials and callbacks are not part of these checkpoints.
- Assignment changes and archiving have no write endpoint yet; the assignment endpoint is a later scoped checkpoint and must not expand into broader staff administration.
