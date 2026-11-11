# TEE-17: WhatsApp webhooks into the inbox

Linear: https://linear.app/sumcap/issue/TEE-17 · Owner: Yel (Java draft, PRs #21–#25), rebuilt on the Django foundation · Status: approved

## References

- Behavior: RF-12, RF-13, RNF-03, RNF-05; [data-model.md](../../docs/engineering/data-model.md) (`WebhookDelivery`, `ChannelAccount`, `ChannelIdentity`, `Conversation`, `Message`, `MessageEvent`); rules R-SECURITY and R-PROVIDER-WRITES.
- Foundation: [ADR 0001](../../docs/engineering/adr/0001-backend-stack.md) and [backend-guide.md](../../docs/engineering/backend-guide.md). Identity classification comes from [TEE-8](TEE-8-contact-identities.md).
- Replaces the Java draft's spec. Django, Postgres and django-tasks already provide its provider registry, JSON development store and restart safety, so those parts are dropped.

## Acceptance criteria

- [ ] A Meta webhook is verified with `X-Hub-Signature-256` over the exact raw bytes before anything is parsed or stored. Missing, malformed or wrong signatures get 403 and store nothing.
- [ ] A signed delivery is stored encrypted once per body, so Meta's retries are no-ops. Its processing task is queued in the same transaction, so a stored delivery is always queued. A body that is not a JSON object is 400.
- [ ] Processing turns a WhatsApp Cloud API payload into identities, conversations, inbound messages and status events, all for configured, active channel accounts only. Events for any other account are dropped and the delivery is `IGNORED` / `unknown_account`; a delivery with no events is `IGNORED` / `no_events`. Items too malformed to identify are skipped without blocking their siblings.
- [ ] A new sender gets an `UNLINKED` identity, or `NEEDS_REVIEW` when the number matches contacts (TEE-8). Nothing is linked automatically.
- [ ] Inbound messages are unique per channel account and provider ID. Replays and echoes never duplicate a message or inflate unread counts. Late messages never move activity backwards or hand the turn back to the clinic. Two deliveries racing on the same message store it once.
- [ ] Message text is stored as received and treated as inert. Unsupported content types become an `UNSUPPORTED` placeholder.
- [ ] Status events are stored once and only move a message forward (`SENT` → `DELIVERED` → `READ`; `FAILED` only before delivery). A status for an unknown message is kept unmatched.
- [ ] Each delivery is processed in one locked transaction. A failure rolls it back, marks it `FAILED` with the error class and stays replayable.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | No, a malformed or a wrong signature | A webhook arrives | 403; nothing stored | 1 |
| 2 | A body re-serialized after signing | It arrives with the original signature | 403 | 1 |
| 3 | A correctly signed webhook sent twice | It arrives | 200 both times; one encrypted delivery; one queued task | 1 |
| 4 | A signed body that is not JSON, or a JSON array | It arrives | 400; nothing stored | 1 |
| 5 | A text from a new sender on a configured account | It is processed | `UNLINKED` identity, conversation with unread 1 and waiting on the clinic, one inert inbound message | 1 |
| 6 | A sender whose number matches a contact | It is processed | `NEEDS_REVIEW`, no contact attached | 1 |
| 7 | The same message in a replay or another delivery | It is processed | Still one message, unread 1 | 1 |
| 8 | A message older than the conversation's last activity, after a staff reply | It is processed | Activity time and waiting-on unchanged | 1 |
| 9 | An unknown or inactive account | A delivery is processed | `IGNORED` / `unknown_account`; nothing created | 1 |
| 10 | A read status, then delivered and failed | They are processed | The message stays `READ`; three events recorded | 1 |
| 11 | A failed status for a pending message | It is processed | `FAILED` with the provider error code | 1 |
| 12 | A status for a message the app does not know | It arrives twice | One unmatched event | 1 |
| 13 | Processing fails halfway | It is replayed | The first attempt left nothing; the replay processes everything once | 1 |
| 14 | Instagram, Messenger or lead-form deliveries | They are processed | They stay `RECEIVED` for their own parsers | 1 |
| 15 | Text, media with caption, button, interactive and location payloads | They are parsed | `TEXT`, `MEDIA`, `INTERACTIVE_REPLY`, `INTERACTIVE_REPLY`, `UNSUPPORTED` | 1 |
| 16 | A non-WhatsApp object or a non-`messages` field (echoes) | It is parsed | No events | 1 |
| 17 | A message, a status and a contact missing required keys next to a valid message | It is processed | The valid message is stored; the delivery is `PROCESSED` | 1 |
| 18 | A delivery whose only status is unsupported | It is processed | `IGNORED` / `no_events` | 1 |
| 19 | Another delivery stores the same message between the check and the insert | It is processed | One message, unread 1, `PROCESSED` | 1 |

## Checkpoints

1. `tee-17/1-webhook-intake`: WhatsApp payload parser, signed store, idempotent processing and statuses (logic)

## Out of scope and open questions

- **Live Meta sandbox proof and runbook** (Java checkpoints 6–7): these wait for ACC-01, the clinic-owned Meta test assets. No personal account may stand in. The live client in `apps/integrations/providers.py` stays `NotImplementedError` until then.
- **Instagram and Messenger parsers** belong to TEE-57, **lead forms** to TEE-29. Their deliveries are stored and wait as `RECEIVED`.
- **Matching status events that arrive before their send is saved**: send (TEE-19) reconciles the unmatched events when it records the provider message ID.
- **Sweeping stale deliveries**: a `RECEIVED` or `FAILED` delivery whose task never ran or failed is replayed by a periodic job (the `webhook_pending` index supports it). That job is follow-up work; until then, replay from the Django shell with `process_stored_webhook`.
- The delivery is stored before its account is resolved, because resolution happens in the task. Unknown-account payloads are purged with the rest 30 days after processing.
