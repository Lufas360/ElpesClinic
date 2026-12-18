# TEE-57: consolidated Messaging delivery

This delivery consolidates the completed local Messaging checkpoints at the user's
request. Preserve the source working copy and its branches; publish a separate draft
delivery PR for PM/maintainer review. Never merge automatically into main.

## Acceptance

- Carry the reviewed Django/React module and its tests without changing runtime
  behavior during consolidation. Keep only the necessary approved Contacts, Journey,
  Scheduling, configuration and tooling integration points.
- Exclude the superseded Java prototype, generated artifacts, private drafts,
  credentials, local environments and real patient information from the PR.
- Reconcile legacy guide/spec links; document deployed callbacks, environment inputs,
  account provisioning, supported Instagram route and remaining live validation.
- Prove runtime source equality with the reviewed local tip except the corrective
  deltas documented below; run the combined gate
  and independent reviews on the delivery. Record existing UI evidence only where
  implementation source is unchanged; do not claim new live-provider proof.
- Publish as draft and update Linear with precise implementation/review/validation
  status. Leave account validation pending and preserve the PM review boundary.

## Validation scope

Tests cover offline provider contracts, persistence, assignment/concurrency,
idempotency, contact linking, explicit appointment replies, notifications, reminder
timing and failure follow-ups. Real authorized Meta send/receive, permissions,
coexistence and channel acceptance remain deferred by the user.

## Corrective deltas found during delivery review

- Replace the composer’s unconditional simulation guarantee with mode-neutral text.
- Preserve an unresolved outbound request and its key when same-key reconciliation
  is rejected (including session/CSRF failures); only a confirmed outcome unlocks it.
- Wrap the conversation-list pagination inside its column to prevent overlap.

These corrections are covered by focused regression tests or matched visual review;
they do not introduce a new design or account-connection workflow.
