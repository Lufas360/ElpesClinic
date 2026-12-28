# TEE-19: Configured WhatsApp template sending

Linear: TEE-19 / MSG-03 · Owner: Yel · Status: approved roadmap R8

## References

- MSG-03 and MSG-06 acceptance criteria supplied by the user: template/window/opt-out rules,
  current booking details, idempotency and ambiguous-delivery safeguards.
- [Reply policy](TEE-19-reply-and-send.md), [integration guide](../../docs/integrations/messaging-module.md).
- Roadmap R8: a configured template catalog and the existing safe outbound flow; simulated
  approval is never evidence of Meta approval.

## Acceptance criteria

- Configuration identifies the WhatsApp account, template name, language and exact parameter count.
  Empty/malformed configuration fails closed. No catalog entry is enabled by default.
- A template not configured for that account/language, an invalid parameter list, inactive account
  or non-WhatsApp channel is rejected before provider invocation or message creation.
- Mock approval is explicit and available only with `INTEGRATIONS=fake`. Live template approval and
  the live client remain a separate authorized-account checkpoint.
- Template sends persist an immutable payload and reuse text dispatch claiming, outcome handling
  and reconciliation. Replaying the same request returns one message; changed payload conflicts.
- Consent still applies outside the text window. Timeout records UNKNOWN and never blindly resends.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Configured simulated account/name/language/count | Validate matching parameters | Immutable parameters returned, no send | 3 |
| 2 | Missing/wrong account, name or language, or simulated approval absent | Validate | Stable refusal, no fallback catalog | 3 |
| 3 | Invalid configuration or parameter types/count/size | Validate | Domain refusal, no dispatch or parameter mutation | 3 |
| 4 | Inactive account, other channel or live mode | Validate | Refused, no simulated approval in live mode | 3 |
| 5 | Eligible assigned conversation with expired text window | Send configured template | Persisted template and one simulated send | 4 |
| 6 | Same key with same/changed template payload or text | Send again | Same result or conflict, no duplicate dispatch | 4 |
| 7 | Opt-out, rejection, timeout or interrupted dispatch | Send/retry | Honest outcome and no blind resend | 4 |

## Checkpoints

3. `tee-19/3-template-catalog` — account-scoped mock catalog and parameter validation (logic).
4. `tee-19/4-persisted-template-send` — durable template payload and shared safe dispatch (logic).

These follow the existing TEE-19 checkpoints; they stack above the current integrated proof.
The user authorized roadmap progression without per-checkpoint approval requests.

## Out of scope and dependencies

- No new public endpoint, UI redesign, template authoring, media or live Meta calls.
- Appointment job creation and dispatch belong to R9 after this boundary. No scheduling, contacts
  or journey code changes are authorized by this spec.
- A live approved catalog and authorized delivery evidence are still required for full MSG-03 closure.

## Checkpoint44: explicit live template allowlist

Keep mock and live catalogs separate. Live mode accepts only an explicitly enabled,
account-scoped template with matching language and parameter count. The trusted
operator supplies the live JSON mapping through configuration; it is not evidence
that Meta approved the template. Empty/malformed/ambiguous configuration fails closed.
Use the existing provider adapter and durable send/outcome path for confirmation
and reminder jobs, with no automatic resend on an unknown result. Validate with
injected fakes only; actual approval, asset authorization and real delivery remain
external acceptance requirements. No new public endpoint is added.
