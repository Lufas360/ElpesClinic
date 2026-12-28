# TEE-20: Mock Instagram inbox bridge

Linear: https://linear.app/sumcap/issue/TEE-20 · Owner: unassigned · Status: approved for mock-only preparation

## References

- Behavior: MSG-04 in [linear-tasks.md](../../docs/internal/linear-tasks.md),
  [TEE-18 shared inbox contract](TEE-18-shared-inbox-contract.md), and
  [TEE-19 mock WhatsApp bridge](TEE-19-mock-whatsapp-inbox-bridge.md).
- Provider reference: the Meta-owned
  [Instagram API collection](https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api)
  for professional-account, message-permission, recipient-initiation, group, and history limits.
- Dependencies: TEE-18 checkpoints 1–3. Official permission proof remains blocked on ACC-01 and
  authorized Instagram test assets.

## Acceptance criteria

- [ ] Represent Instagram readiness without contacting Meta: a mock professional account and the
  selected login route's message-management permission are required, and the result remains
  explicitly non-live.
- [ ] Permit a simulated text reply only after that provider-scoped participant has initiated a
  conversation and while its deterministic 24-hour mock reply window is active.
- [ ] Return stable, actionable reasons for a missing professional account, missing or revoked
  permission, recipient initiation required, expired replies, and unsupported actions without
  treating the whole text conversation as successful.
- [ ] Represent provider history as partial or unavailable rather than empty or complete, while
  preserving locally retained messages across permission loss and later inbound events.
- [ ] Route and deduplicate simulated Instagram inbound, reply, provider failure, ambiguous outcome,
  and self-echo events through the existing provider-neutral inbox contract.
- [ ] Route by the stable provider-scoped participant ID. Usernames are display-only, may change,
  and never merge two identities or conversations.
- [ ] Keep the integration explicitly `MOCK_ONLY`: no Meta tokens, network calls, real accounts,
  patient data, or claim of official Instagram validation is added.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | A mock professional account with the required message permission | Readiness is evaluated | Text inbound/reply is available but the connection is explicitly `MOCK_ONLY` | 1 |
| 2 | A consumer account, missing permission, or revoked permission | Readiness is evaluated | One stable actionable reason is returned and unrelated permissions do not compensate | 1 |
| 3 | No qualifying inbound exists for the participant | Staff attempts a reply | It is rejected as `RECIPIENT_INITIATION_REQUIRED` before any provider attempt | 1 |
| 4 | The last qualifying inbound is exactly 24 hours old or one instant older | Staff attempts a reply | The exact boundary is allowed and the older case is `REPLY_WINDOW_EXPIRED` | 1 |
| 5 | An older out-of-order inbound or a future timestamp arrives | Reply eligibility is evaluated | The old event cannot reopen the window and the future timestamp is rejected | 1 |
| 6 | A text conversation supports replies but an action or content type does not | The unsupported action is evaluated | Only that action is unavailable and the connection is not falsely marked disconnected | 1 |
| 7 | Provider history is incomplete or unavailable | History capability is reported | The gap is explicit and distinguishable from an empty or complete history | 1 |
| 8 | A fictional Instagram text arrives for a new provider-scoped participant | The bridge receives it | One unlinked `INSTAGRAM` conversation and history item appear through the existing contract | 2 |
| 9 | One participant changes username, or two participant IDs share one username | New inbound events arrive | The first conversation stays stable and the distinct IDs never merge | 2 |
| 10 | A duplicate event, duplicate provider message, or outbound self-echo arrives | It is reconciled | One message remains and unread/pending state is not inflated | 2 |
| 11 | A qualifying inbound is inside the reply window | Staff sends text | The provider is called once using the stable participant ID and the accepted message appears in history | 2 |
| 12 | The reply is expired, permission is missing, or the connection is disconnected | Staff sends text | A stable visible failure remains, pending reply stays true, and provider attempts stay zero | 2 |
| 13 | The provider rejects or returns an ambiguous timeout | The same or conflicting idempotency key is retried | The original result/message is reused, while changed content or conversation conflicts | 2 |
| 14 | Locally retained history has a declared provider gap | A later inbound arrives | It appends to the stable conversation without replacing messages or claiming the gap was filled | 2 |
| 15 | Injection-shaped text/username or unsupported raw content arrives | It is projected | Text remains inert, unsupported content uses the fixed placeholder, and raw private data does not leak | 2 |
| 16 | A conversation is missing or outside clinic/staff scope | It is read or replied to | Both cases expose the same safe not-found behavior and no participant or permission detail | 2 |

## Checkpoints

1. `tee-20/1-instagram-capability-policy` — mock access, reply eligibility, and history limits (logic)
2. `tee-20/2-mock-instagram-inbox-bridge` — policy-aware Instagram flow through the shared inbox (logic)

## Out of scope and open questions

- No OAuth flow, App Review, real webhook, send/history network call, secret, or authorized account
  evidence. The exact Meta login route and granted scope set remain a later ACC-01 decision.
- TEE-20 cannot be marked fully complete until its authorized live-account evidence exists.
- No groups, media delivery, shares, reactions, story-specific rendering, private replies to comments,
  comment moderation, post publishing, or cold outbound messaging.
- No visual inbox or React client changes. This stack reuses the existing provider-neutral read/send
  contract so later frontend and production adapters do not need provider payload shapes.
- A provider history gap never deletes local history and never claims that unavailable older records
  were imported.

## Checkpoint23 — Current React/DB acceptance (R7)

The approved Messaging roadmap extends the earlier logic-only bridge with a small
existing-history UI change: show fixed Portuguese explanations for known Instagram
FAILED outbound outcomes (expiry, permission, professional account, recipient
initiation, invalid timestamp and unsupported action). Scope explanations by the
conversation's channel. Unknown/untrusted codes use a safe generic explanation;
never render provider error details or treat inbound metadata as a failed send.

State explicitly that this is local history and older messages may be unavailable;
do not imply a complete Meta import. Keep the existing layout/tokens/actions, staff
session, contact picker, assignment and API. No new endpoint/provider connection.

Tests first cover all known reasons, safe fallback, inbound and cross-channel guards,
and the local-history notice. Integration proof must include a signed byte-distinct
replay through the real worker without duplicate messages, invalid signature with
no storage, real eligible-contact association, staff claim/reply and persisted
expiry failure visible after reload at desktop/mobile sizes. Record before/after
IDs, author and honest outcome; restore only isolated fixture clocks afterward.

This remains fake-provider evidence. No OAuth, real permission/account proof,
App Review, live network send/history or complete MSG-04/Linear closure is claimed.
