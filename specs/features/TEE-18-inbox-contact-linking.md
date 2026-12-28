# TEE-18: Contact association from the inbox

Linear: https://linear.app/elpesclinic/issue/TEE-18/msg-02-build-the-shared-conversation-inbox
Status: approved roadmap R6, autonomous sequential execution.

## References

- Behavior: R6 in the existing messaging roadmap; authenticated contacts list and
  versioned channel-identity link/unlink API contracts.
- UI: frontend-preview/#mensagens, design.md and docs/design/overlays.md. Preserve
  the current screen and shared dialog pattern; no Contacts screen redesign.

## Acceptance criteria

- Search eligible contacts through the existing backend API, with pagination and
  explicit loading, empty and error states. No fake contact catalog in production.
- Link an unknown identity only after staff explicitly select and confirm a contact.
  Two identities may link to one contact while retaining separate conversations.
- Use the observed identity version. Conflicts require fresh state; unlink preserves
  history. Do not silently link by name or coincidental phone match.
- Preserve the provider-neutral contract and backend permissions. No new endpoint,
  database or provider connection is required for this feature.

## Checkpoints

16. Typed contact search client (logic): query text and page are isolated in the
    cache; use twenty results per page. Surface API errors without automatic retry.
17. Explicit contact selection and versioned link/relink controls (UI).
18. Explicit versioned unlink controls (UI).
19. Persisted multi-identity and reload proof (validation).

## Test cases

| Given | When | Then | Checkpoint |
| --- | --- | --- | --- |
| Literal phone query and page two | Search | Exact query and page reach existing API | 16 |
| Empty query or no matches | Read | Valid empty page, no invented contacts | 16 |
| Unauthorized or unavailable API | Read | Error, no automatic retry or success data | 16 |
| An older search page is cached | Change query/page | Old contacts are not shown as new matches | 16 |
| Unknown sender and eligible contact | Confirm link | Existing history remains, chosen contact appears | 17–19 |
| Concurrent identity change | Submit stale version | Conflict and explicit refresh; no overwrite | 17–19 |
| Two fictional identities | Link to one contact | Separate histories survive reload | 19 |

## Limits

Checkpoint 16 is a data-client foundation, not a finished association UI. Candidate
review and live Meta credentials remain separate capabilities; no patient fixtures.

Checkpoint 17 freezes the identity/version observed when its dialog opens. Search
filters alone do not modify an association; discarding a selected contact requires
an explicit action. Pending/ambiguous writes lock editing and dismissal, with only
manual same-intent retry. A conflict requires closing and reviewing fresh state;
never automatically retry with a newer version. Reuse the standard Messaging dialog
and its safe/destructive discard treatment. Do not expose candidate-review payloads.

A contact selection remains dirty even after changing the search or page clears the
radio selection. The association dialog belongs to the stable inbox, so sidebar
polling (including an empty filtered page) cannot discard a pending or ambiguous
write. Restore focus to its original trigger when available, otherwise the current
conversation heading or the inbox itself.

Checkpoint 18 adds a distinct unlink confirmation for a currently associated
identity. It removes only that identity's link: no contact or conversation deletion
and no effect on sibling identities. Freeze the version at open; keep pending and
ambiguous attempts in the stable inbox owner. Manual retry reuses the same version;
409 locks further writes until fresh review. Refresh the inbox/history after every
outcome and restore focus even when unlink removes its own header trigger.
If the inbox refresh fails, association controls remain disabled on cached rows;
staff must successfully refresh before opening another link/unlink confirmation.

Checkpoint19 validates the completed association contract with PostgreSQL and a
fresh authenticated reader: two WhatsApp identities plus Instagram/Messenger share
one contact while keeping four histories. Unlink each independently, reject stale
and replayed versions, preserve sibling links/contact/messages, and expose no
candidate payload in inbox reads. Existing behavior already satisfies these tests;
this checkpoint adds acceptance coverage/documentation, not another runtime or UI.
Manual browser/DB evidence from checkpoints17/18 complements the API proof. Live
Meta-account evidence and the remaining notification/reminder roadmap stay open.
