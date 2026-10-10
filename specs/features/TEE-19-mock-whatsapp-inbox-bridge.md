# TEE-19: Mock WhatsApp inbox bridge

Linear: https://linear.app/sumcap/issue/TEE-19 · Owner: unassigned · Status: approved for mock-only preparation

## References

- Behavior: MSG-03 in [linear-tasks.md](../../docs/internal/linear-tasks.md),
  [TEE-17 WhatsApp provider proof](TEE-17-whatsapp-provider-proof.md), and
  [TEE-18 shared inbox contract](TEE-18-shared-inbox-contract.md).
- Dependencies: TEE-17 checkpoints 1–5 and TEE-18 checkpoints 1–3. An official Meta connection
  remains blocked on ACC-01 and authorized test assets.

## Acceptance criteria

- [ ] Model the WhatsApp reply decision without contacting Meta: staff free text is allowed only
  during a simulated 24-hour service window; otherwise a simulated approved template is required.
- [ ] A recipient marked opted out is rejected before a provider send attempt, regardless of window
  or template state.
- [ ] Route simulated WhatsApp inbound, reply, delivery-failure, duplicate and self-echo events
  through the existing provider-neutral inbox contract without duplicate messages or false success.
- [ ] Keep the integration explicitly `MOCK_ONLY`; no Meta credentials, real phone numbers,
  network calls or claims of official WhatsApp validation are added.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | A recipient replied less than 24 hours ago | Staff sends free text | The policy permits the reply | 1 |
| 2 | No inbound reply exists, or it is older than 24 hours | Staff sends free text | The policy rejects it as requiring a template | 1 |
| 3 | The service window is closed | Staff sends a simulated approved template | The policy permits the reply | 1 |
| 4 | The recipient opted out | Staff sends free text or a template | The policy rejects it before provider invocation | 1 |
| 5 | A boundary instant exactly 24 hours after the last inbound reply | Staff sends free text | The policy behaves deterministically and documents the inclusive boundary | 1 |
| 6 | An eligible simulated WhatsApp conversation | Inbound then staff reply events arrive | The same inbox list/history contract exposes the conversation and reply | 2 |
| 7 | A duplicate inbound event or self-echo arrives | The bridge reconciles it | One message remains in history and unread state is not inflated | 2 |
| 8 | The mock provider rejects, times out, disconnects or later fails delivery | Staff sends a reply | The inbox exposes the actionable state without falsely marking it sent | 2 |
| 9 | An ineligible or opted-out recipient | Staff attempts a reply | The bridge does not call the mock provider and returns a stable failure code | 2 |

## Checkpoints

1. `tee-19/1-whatsapp-reply-policy` — mock reply window, template and opt-out policy (logic)
2. `tee-19/2-mock-inbox-bridge` — policy-aware simulated WhatsApp bridge and inbox proof (logic)

## Out of scope and open questions

- Official Meta onboarding, live webhooks, real sends, credentials, personal WhatsApp accounts,
  media, groups, calls, reactions, Instagram and Messenger are out of scope.
- The 24-hour policy is represented only as a deterministic simulation. Production template approval,
  consent source, opt-out persistence and real provider validation require product and Meta decisions.
- TEE-19 cannot be marked fully complete until its authorized live-connection evidence exists.
