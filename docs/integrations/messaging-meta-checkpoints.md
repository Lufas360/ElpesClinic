# Instagram mock capability checkpoint

> Historical checkpoint note. The combined local stack has since added webhook
> parsing and a Meta HTTP client. For current boundaries and verification steps,
> see [the messaging handoff](messaging-handoff.md); live validation remains open.

Status: implemented locally; G1 passed; G3 and human sign-off pending.

This checkpoint prepares a dedicated, explicitly `MOCK_ONLY` Instagram adapter for the Django
messaging backend. It has no Meta network calls, tokens, real accounts or webhook parser.

The adapter evaluates the selected login route's declared message-management permission,
professional-account requirement, participant initiation, inclusive 24-hour text-reply window,
unsupported actions and declared provider-history gaps. A permission associated with another
route does not make the selected route ready. Its send boundary rejects unavailable, expired and
unsupported sends before writing to the mock outbox.

The next checkpoint adds Instagram inbound event normalization and persistent inbox projection.
Use the [current handoff](messaging-handoff.md) and [deployment runbook](meta-deployment.md).
