# TEE-19: Reply policy and sending from the inbox

Linear: https://linear.app/sumcap/issue/TEE-19 · Owner: Yel (Java draft, PRs #31–#32), rebuilt on the Django foundation · Status: approved

## References

- Behavior: RF-12, RF-13, RF-26; rules R-PROVIDER-WRITES; [data-model.md](../../docs/engineering/data-model.md) (`Message`, `MessageEvent`, `ConsentRecord`).
- Meta's customer service window: free text only within 24 hours of the customer's last message; outside it, an approved template.
- Builds on [TEE-17](TEE-17-whatsapp-webhooks.md) (status events) and [TEE-18](TEE-18-inbox-reads.md) (the history that shows the result).

## Acceptance criteria

- [ ] Staff may send free text only while the customer's last inbound message is less than 24 hours old. At exactly 24 hours, or with no inbound message, the reply is refused with `template_required`. Templates are not bound by the window.
- [ ] A linked contact whose latest `MESSAGING` consent is declined or withdrawn is refused with `opted_out` before anything else, templates included. A later grant lifts it.
- [ ] A refused reply never reaches the provider and creates no message.
- [ ] A send is saved `PENDING`, then becomes `SENT` only on provider confirmation, or `FAILED` with the provider's code. An ambiguous failure stays `PENDING` with `provider_unavailable` and is never resent automatically.
- [ ] `client_request_key` makes sends idempotent. The same key and text return the same message without resending, and the same key with other text or another conversation is a 409. A staff retry of a pending message reuses the key, which the provider deduplicates.
- [ ] Status events that arrived before the send was saved are applied when it is.
- [ ] The conversation waits on the contact only after a confirmed send.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Last inbound 23h59 ago | The policy is checked for free text | Allowed | 1 |
| 2 | Last inbound exactly 24h ago, or none | The policy is checked for free text | `template_required` | 1 |
| 3 | Window closed | The policy is checked for a template | Allowed | 1 |
| 4 | Linked contact with withdrawn `MESSAGING` consent | Free text or template | `opted_out` | 1 |
| 5 | Withdrawn, then granted later | Free text in the window | Allowed | 1 |
| 6 | An open window | Staff send | 201 `SENT`; provider called once; conversation waits on the contact | 1 |
| 7 | The same key and text twice | Staff send | Same message; one provider send | 1 |
| 8 | A used key with other text or another conversation | Staff send | 409; nothing sent | 1 |
| 9 | Window closed or contact opted out | Staff send | 400 with the code; no provider call; no message | 1 |
| 10 | The provider rejects | Staff send | `FAILED` / `provider_rejected`; still waiting on the clinic | 1 |
| 11 | The provider times out, then staff retry with the same key | Staff send twice | `PENDING` / `provider_unavailable`, then the same message `SENT`; one delivery | 1 |
| 12 | A DELIVERED event stored before the send was saved | The send completes | The message is `DELIVERED` and the event is matched | 1 |
| 13 | Signed out | Staff send | 401; nothing sent | 1 |

## Checkpoints

1. `tee-19/1-reply-and-send`: reply policy, opt-out purpose, idempotent send and status reconciliation (logic)

## Out of scope and open questions

- **Sending templates**: the policy allows them, but there is no template catalog or endpoint yet. A clinic-approved template list is needed first.
- **Recording opt-outs**: staff record a `MESSAGING` decision through the existing consents endpoint. Detecting "STOP"-style replies automatically is not in scope.
- **Unlinked identities cannot carry an opt-out** until they are linked, because consent belongs to a contact.
- **Live sends** wait for ACC-01, the Meta test assets. The fake provider exercises every outcome.
