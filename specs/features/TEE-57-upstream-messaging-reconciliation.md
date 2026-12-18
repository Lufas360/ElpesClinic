# TEE-57: Reconcile merged Meta transport with the local messaging stack

Checkpoint: `tee-57/24-upstream-reconciliation`, stacked above the existing
Instagram visual checkpoint. This is a prerequisite to resuming channel acceptance.

## Objective and boundary

Integrate main `f5632edd60df20bb419779235868e218ce1f7ce2` (including PRs
#66–#68) into the working copy without discarding existing inbox safety rules.
Only messaging, its provider boundary, API hooks, tests and the inbox unread badge
are affected. No authentication, calendar, contacts or Journey implementation is
replaced. Existing personal planning drafts stay uncommitted. No publication.

## Required behavior

- The configured live Meta adapter remains available. Dedicated Instagram and
  Messenger fakes retain their deterministic capability policies and text-only
  mock projection. Live delivery/read/echo parsing must not resolve to a mock
  parser with a colliding function name. Provider selection is explicit.
- One durable database claim protects each actual provider attempt. A timeout
  after possible dispatch is UNKNOWN and same-key lookup never resends it.
  A proven pre-dispatch failure remains PENDING/provider_unreachable: a deliberate
  same-key retry may dispatch only after current policy and current assignment
  are checked. Retry admission serializes with claim/release. Renew the dispatch
  timestamp and preserve early/late callback reconciliation; callbacks can advance
  UNKNOWN without regressing delivered/read outcomes.
- Staff ownership and original-author checks remain mandatory. Contact linking,
  appointment visibility and atomic assigned change-request tasks remain intact.
- Both frontend API surfaces require the observed unread revision. The merged
  hooks share the existing unread query cache and refresh active inbox/history
  reads without delaying a successful mutation on a stalled background refresh.
  A failed unread refresh hides a stale badge.
- Restore any text encoding changed during Windows conflict editing; UI copy
  remains Portuguese. No layout redesign or additional channel feature.

## Evidence required

1. Retain the merged transport, callback, race and classification tests; adapt
   their setup to explicit channel selection, assigned staff and required task
   fields. Assert UNKNOWN for ambiguous transport results instead of PENDING.
2. Tests first reproduce fake parser keyword incompatibility, live Messenger
   delivery parser shadowing, missing mark-read revision, and retry after release
   or reassignment. Verify both fake and live parsing without network calls.
3. Run the entire behavior gate on the reconciled tree. Existing pre-rebase
   results alone cannot certify this integration.
4. Fresh visual review of the affected inbox states and two independent code
   reviews must pass. Review the resolution delta as well as this checkpoint's
   follow-up fixes; keep all gate artifacts outside version control.

## Limits

Transport tests stub the HTTP exchange. They are not authorized-account proof or
evidence of an actual Meta send. MSG-01/03/04/05 remain subject to live acceptance.
No notification scheduling or reminder implementation is part of this checkpoint.
