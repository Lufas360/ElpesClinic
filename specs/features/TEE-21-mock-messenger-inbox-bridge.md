# TEE-21: Mock Messenger inbox bridge

Linear: TEE-21 · Owner: unassigned · Status: approved for mock-only preparation

## References

- Behavior: MSG-05 in [linear-tasks.md](../../docs/internal/linear-tasks.md),
  [TEE-18 shared inbox contract](TEE-18-shared-inbox-contract.md), and the existing Instagram
  mock bridge in [TEE-20](TEE-20-mock-instagram-inbox-bridge.md).
- Implementation: the Django messaging and integrations modules selected by
  [ADR 0001](../../docs/engineering/adr/0001-backend-stack.md). The earlier Java module is legacy
  reference code and is not a second backend.
- Provider reference: Meta Messenger Platform requirements for Page-scoped messaging permissions
  and reply-window rules. Official verification remains blocked on ACC-01 and authorized Page
  assets.

## Acceptance criteria

- [x] Represent mock Page readiness and selected message-management permission without contacting Meta.
- [x] Permit simulated text replies only for a Page-scoped participant inside a deterministic reply
  window, returning stable failures for unavailable access, no initiation, expiry and unsupported actions.
- [x] Keep all behavior explicitly `MOCK_ONLY`: no tokens, network calls, real Pages, patient data or
  claim of official validation.
- [x] Reuse the provider-neutral inbox contract; stable provider-scoped IDs, inbound projection,
  delivery states and idempotency must not expose Messenger payloads to the frontend.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | A mock Page with its selected message permission | Readiness is evaluated | Text messaging is available but visibly `MOCK_ONLY` | 1 |
| 2 | A missing, revoked or unrelated-route permission | Readiness is evaluated | A stable actionable reason is returned | 1 |
| 3 | A participant without a qualifying inbound, at the boundary, or outside the window | Text reply is evaluated | Initiation is required; the boundary is allowed; expiry is rejected | 1 |
| 4 | A non-text action | It is evaluated | Only that action is rejected; the connection is not marked unavailable | 1 |
| 5 | A fictional Page text arrives for a new participant | The bridge receives it | One unlinked `MESSENGER` conversation and local history item appear | 2 |
| 6 | A duplicate event, self-echo or changed display name | It is received | Identity is stable and unread/history are not duplicated | 2 |
| 7 | A qualifying inbound, rejected policy, disconnected Page or timeout | Staff sends text | The outcome is recorded once, no prohibited send occurs and retries do not duplicate | 3 |

## Checkpoints

1. `tee-21/1-messenger-capability-policy` — mock Page readiness and Page+participant reply policy (logic)
2. `tee-21/2-messenger-inbound-projection` — provider-neutral inbound messages and stable identity (logic)
3. `tee-21/3-messenger-outbound-replies` — safe replies, failures and idempotency (logic)
4. `tee-21/4-messenger-notes` — mock limitations and future official connection notes (logic)

## Out of scope and open questions

- No OAuth, App Review, live webhook, history or send request, secret, real Page, comments, post
  publishing, groups, media, reactions or cold outbound messaging.
- No frontend change, email/SMS support or automatic contact linking.
- A future authorized connection needs its own credentials, account ownership decision and runbook.

## Checkpoint25 — Current React/DB acceptance (R7)

The approved roadmap extends the earlier logic-only bridge with fixed Portuguese
explanations for Messenger FAILED outbound outcomes: reply expiry, permission
missing/revoked, Page required, recipient initiation, invalid timestamp,
unsupported action and unavailable access. Resolve codes through the existing
provider-scoped safe allowlist; unknown and prototype-property names use the
generic explanation. Never expose raw provider detail, label inbound metadata as
failed sending, or apply a Messenger reason to another channel.

State that Messenger history is local and older messages may be unavailable.
Keep the current layout, tokens, API, staff session, picker and assignment flow.
No additional endpoint or provider connection is needed.

Tests first cover known reasons, fallback, cross-channel/direction/state guards
and the local-history notice. Manual proof must associate an existing eligible
fictional contact, exercise staff assignment/reply, persist an expired failure,
reload desktop/mobile, compare API/ORM IDs and authors, process a signed distinct
replay through the actual worker without duplicate messages, and reject an
invalid signature without storage. Restore only isolated fixture clocks.

This checkpoint does not prove authorized Page access or an actual Meta send;
it cannot by itself close the complete MSG-05 acceptance criteria.
