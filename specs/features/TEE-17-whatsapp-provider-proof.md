# TEE-17: WhatsApp provider proof

Linear: https://linear.app/sumcap/issue/TEE-17 · Owner: unassigned · Status: approved

## References

- Behavior: MSG-01 in [linear-tasks.md](../../docs/internal/linear-tasks.md) and the kernel, provider,
  storage, inbound/outbound, security, error, and runbook sections of the
  [messaging integration plan](../../docs/integrations/messaging-plan.md).
- Dependencies: ACC-01 for clinic-owned Meta assets and an authorized sandbox test; TEE-8 for
  contact/channel-identity contracts; the future backend and database may replace adapters without
  changing this domain contract.
- Official provider behavior must be verified against current Meta documentation when checkpoints
  4, 6, and 7 begin.

## Acceptance criteria

- [ ] Represent text messages, provider events, connections, capabilities, send outcomes, and
  storage/provider ports through one provider-neutral Java contract.
- [ ] Keep provider, channel, clinic connection, participant, event, and message namespaces explicit.
- [ ] Never report a provider write as sent before provider confirmation; ambiguous outcomes remain
  `unknown` and are not retried blindly.
- [ ] Publish a stable OpenAPI skeleton for health and connection status without exposing secrets or
  provider configuration.
- [ ] Provide a fixed-path, single-process JSON development store that is restart-safe, validates
  the complete document, writes atomically, and refuses to start in production.
- [ ] Verify Meta webhook signatures over the exact raw bytes before parsing or side effects, then
  resolve only a configured clinic asset and deduplicate events transactionally.
- [ ] Provide a mock provider that exercises normalized send, receive, delivery, failure, unsupported,
  and ambiguous outcomes without contacting Meta.
- [ ] On clinic-authorized Meta test assets, prove one approved send, recipient reply, and observed
  delivery or failure flow without committing secrets or personal data.
- [ ] Document official sandbox connection, limitations, evidence, troubleshooting, and teardown.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | A valid inbound text event | It is normalized | Opaque IDs, connection namespace, content and UTC provider/server instants are preserved | 1 |
| 2 | Equal participant, event or message IDs in different provider/channel/connection namespaces | They are compared | They remain unrelated | 1 |
| 3 | A late provider event | It is normalized after a newer receipt | Provider chronology and immutable server receipt time remain distinct | 1 |
| 4 | An unsupported capability | A command is checked | It fails with a stable unsupported result before any provider invocation | 1 |
| 5 | Zero or multiple providers match a connection | The registry resolves it | Resolution fails closed without accepting a client-selected provider | 1 |
| 6 | Provider rejection, confirmation, or timeout | A send result is normalized | It becomes rejected, accepted, or unknown; none is falsely reported as delivered | 1 |
| 7 | A health request | Configuration is absent or degraded | A safe response is returned without tokens, asset IDs, paths or internal errors | 2 |
| 8 | A configured connection | Status is requested | State and supported capabilities use the normalized contract | 2 |
| 9 | Wrong content type, unknown mutation fields, oversized body or invalid ID | The API validates a request | It returns the documented safe error and performs no mutation | 2 |
| 10 | Production mode | A development-only endpoint or simulator is requested | It is unavailable | 2 |
| 11 | The OpenAPI contract | Its examples are inspected | Fictional examples cover disconnected, unsupported, conflict and ambiguous outcomes | 2 |
| 12 | Messages, event receipts and idempotency records exist | The JSON store restarts | All normalized data and instants are preserved exactly | 3 |
| 13 | Malformed or partially written JSON | The store opens | Startup fails explicitly without silently replacing the last valid data | 3 |
| 14 | Two writes arrive together | The development store commits them | Writes serialize and neither update is lost | 3 |
| 15 | An inbound event is stored | Its deduplication receipt is committed | Both appear atomically, never one without the other | 3 |
| 16 | Production mode and a fixed store path | The JSON adapter starts | It refuses before opening or creating any file; message input never changes the path | 3 |
| 17 | A missing, malformed or incorrect Meta signature | A webhook arrives | It is rejected before parsing, resolving, persisting, logging content or calling providers | 4 |
| 18 | Equivalent JSON with different raw bytes | Its original signature is reused | Verification fails because exact bytes are signed | 4 |
| 19 | A valid signature names an unknown clinic asset | The webhook is handled | Nothing is persisted and no provider fetch occurs | 4 |
| 20 | A duplicate or partially failing webhook batch | It is retried | Successful members are neither lost nor duplicated; failed members remain retryable | 4 |
| 21 | The same send and idempotency key repeat | The mock provider handles them | One normalized message and one provider send result are reused | 5 |
| 22 | An idempotency key repeats with different text | The mock provider handles it | A conflict is returned and nothing new is sent | 5 |
| 23 | Mock acceptance, rejection, timeout and later status events | They are processed | Status is monotonic; unknown is not automatically resent; self-echoes do not duplicate | 5 |
| 24 | Injection-shaped text or unsupported content | It is received through the mock | Text remains inert and unsupported content becomes a safe placeholder | 5 |
| 25 | ACC-01 prerequisites are incomplete | The Meta sandbox checkpoint is requested | Work stops with a dependency block; no personal substitute account is used | 6 |
| 26 | Authorized Meta test assets and a fictional approved message | Send, reply and webhook events occur | One outbound and one inbound flow are normalized with delivery/failure evidence | 6 |
| 27 | A signed event names a different phone asset or credentials expire | It is processed | No data crosses assets and connection state becomes actionable | 6 |
| 28 | Sandbox evidence is recorded | It is reviewed | IDs are redacted and no token, signature, real number, raw payload or personal content is present | 6 |
| 29 | A fresh operator follows the runbook | They configure, test and tear down the sandbox | Every prerequisite, command, expected result, limitation and stop condition is explicit | 7 |
| 30 | Troubleshooting and privacy review | The runbook is completed | Stable errors cover common failures and teardown confirms tunnel/token cleanup | 7 |

## Checkpoints

1. `tee-17/1-messaging-kernel` — normalized domain and provider/storage ports (logic)
2. `tee-17/2-endpoint-skeleton` — health, connection status and OpenAPI contract (logic)
3. `tee-17/3-development-store` — fixed-path disposable JSON adapter (logic)
4. `tee-17/4-webhook-security` — raw signature verification, asset routing and deduplication (logic)
5. `tee-17/5-mock-provider` — safe send/receive/status simulation (logic)
6. `tee-17/6-meta-sandbox` — clinic-authorized WhatsApp test-number proof (logic)
7. `tee-17/7-sandbox-runbook` — setup, limitations, troubleshooting and teardown (logic)

## Out of scope and open questions

- No unofficial WhatsApp Web automation, personal substitute account, production token, real patient
  data, media/file handling, groups, calls, reactions, stickers, AI, email inbox or history scraping.
- The JSON store is disposable development infrastructure, never the production source of truth.
- Production HTTP framework, staff authentication, database, queues and hosting remain separate
  foundation work; ports in this issue must allow those adapters without duplicating domain rules.
- Checkpoint 6 cannot begin until ACC-01 confirms ownership, authorized test assets, onboarding route,
  recipient eligibility, coexistence/migration position, and history limitations.
