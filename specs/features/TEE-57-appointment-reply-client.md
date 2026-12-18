# TEE-57 Typed appointment reply client

## References and scope

Roadmap R11; existing atomic classify endpoint and generated ClassifyRequest/Message schema.
Parent tee-57/11-atomic-appointment-replies. Logic only, no visual changes or new framework.

## Acceptance criteria

- Export useHandleAppointmentReply from the existing typed API boundary. CONFIRMED accepts
  messageId/appointmentId/reply only; CHANGE_REQUEST/CANCEL_REQUEST also require owner/deadline.
- Use the existing same-origin session/CSRF client. Preserve owner and deadline strings as given.
- Disable automatic write retries even when the QueryClient globally enables mutation retries.
  Do not optimistically classify or create task data; return the authoritative response/error.
- After success or failure invalidate all messaging list/history pages and follow-up lists, so
  stale conflicts or lost HTTP responses can be reconciled by subsequent reads. Leave me and
  Agenda caches alone because the operation does not modify bookings or authentication.

## Test cases

All three intents send the correct body; result is returned; list/history/task query prefixes
refresh while unrelated caches remain valid; 400/403/409/500 and network errors propagate after
one HTTP attempt with no optimistic cache update and no reported success.

## Checkpoint and remaining work

1. tee-57/12-appointment-reply-client (logic): typed hook, regression tests and usage guide.

The hook is not a UI control and not live Meta proof. Staff forms, eligibility/contact/appointment
selection, safe manual retry handling, task resolution and visual/manual evidence remain separate.
