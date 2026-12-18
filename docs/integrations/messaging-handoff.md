# Messaging: local verification and connection handoff

This document describes the combined Django/React messaging checkpoints. Their
presence in a local stack does not imply they have been merged, deployed, or
accepted. Check the target branch and migration state before using this guide.

## Runtime and scope

The running inbox is `backend/apps/messaging` and `src/messaging`. It uses the
project's staff session, PostgreSQL and database task worker. The superseded Java prototype is excluded from this delivery.

The inbox reads persisted conversations and history for WhatsApp, Instagram and
Messenger. Staff can claim/release conversations, send text replies, and review
contact links. Appointment replies require an explicit staff action; they do not
silently change the appointment. Notification jobs and reminder follow-ups use the
existing scheduling and task boundaries. Send outcomes include an explicit unknown
state; an unknown outcome is not permission to send again blindly.

One reminder is planned at the same Lisbon local time on the previous day. A booking
at exactly 24 elapsed hours or less gets no reminder. Ambiguous or nonexistent local
times generate a staff review instead of an automatic send.

## Run and verify locally

Use a development checkout, fictional data and the prerequisites in the root
README. Start Docker Desktop and from the repository root run `./dev.sh` on
macOS/Linux or `.\dev` in Windows PowerShell. The launcher starts the API, worker
and frontend; open `http://127.0.0.1:5173/#mensagens`. It initializes `.env` if
missing and applies migrations and seeds development data at startup: use a separate
development database and retain its encryption keys. Do not run reset against data
you need to keep. `INTEGRATIONS=fake` is the development simulation; production
configuration rejects fake integrations.

From the repository root, `npm run gate` runs the project checks, including backend
tests against PostgreSQL. To run just the booking-to-worker reminder regression:

```sh
cd backend
uv run --frozen python -m pytest -q apps/messaging/tests/test_confirmation_creation.py -k through_database_worker
```

The test uses fictional records, a frozen clock, a database worker and a fake
WhatsApp provider. It covers the normal, cancelled, rescheduled and reminder
opt-out cases, and checks that repeated worker runs do not duplicate sends. It does
not exercise Meta or establish that a real message was delivered. The simulated
template catalog is supplied by the test through `MESSAGING_MOCK_WHATSAPP_TEMPLATES`;
there is no default approved catalog in this checkpoint.

## API and connection boundary

Staff endpoints require the application's authenticated session. The generated
schema at `/api/v1/schema` is the detailed contract. The main inbox routes are:

- `GET /api/v1/conversations` and `GET /api/v1/conversations/{id}/messages`.
- `POST /api/v1/conversations/{id}/claim`, `/release`, `/read` and `/messages`.
- `POST /api/v1/channel-identities/{id}/link` and `/unlink`.
- `POST /api/v1/messages/{id}/classify` and `GET /api/v1/messaging/attention`.

The callback is `/api/v1/webhooks/meta/{source}`, with `whatsapp`, `instagram`
or `messenger` as the source. Its GET verifies the subscription challenge using
`META_VERIFY_TOKEN`; POST checks `X-Hub-Signature-256` against the raw body with
`META_APP_SECRET` before accepting a delivery for background processing.

The code also contains a Meta HTTP text and WhatsApp template client selected by
`INTEGRATIONS=live`.
Its configuration reads `META_ACCESS_TOKEN` (or `WHATSAPP_ACCESS_TOKEN` as a
fallback), `META_PAGE_ACCESS_TOKEN`, `META_PAGE_ID` and `META_GRAPH_VERSION`.
Use a server-side secret store; never commit credentials or include them in logs,
fixtures or screenshots. Account IDs and active channel identities must correspond
to the authorized assets. These configuration names describe code inputs, not proof
that the app, permissions, webhook subscription or a specific account is ready.

Before enabling a real connection, the responsible team must obtain authorized test
assets, determine the current Meta permissions and review requirements, configure
an HTTPS callback and secrets, and run controlled send/receive and event tests for
each channel. The actual provider behavior, supported history and delivery events
must be verified for each channel. Avoid assuming that a fake `SENT` state proves
Meta delivery. Reconcile unknown outcomes instead of automatically resending.

### Configuring WhatsApp notification templates

Live template dispatch is disabled by default. A trusted operator may set
`MESSAGING_LIVE_WHATSAPP_TEMPLATES` to a JSON object keyed by the authorized
WhatsApp phone-number ID. Under that key, configure template names with `language`,
integer `parameter_count`, `notification_kind` (`CONFIRMATION` or `REMINDER_24H`)
and `enabled: true`. For the current booking workflow each body has two text
parameters: date and time. Configure exactly one enabled template per kind per
account; missing, disabled, malformed or ambiguous entries fail closed.
Invalid JSON, duplicate keys and decimal or non-finite numeric values prevent
startup rather than silently choosing a value. Parameter counts must be integers.

For example, with fictional identifiers only:

```json
{"fictional-phone-id":{"fictional-confirmation":{"language":"pt_PT","parameter_count":2,"notification_kind":"CONFIRMATION","enabled":true},"fictional-reminder":{"language":"pt_PT","parameter_count":2,"notification_kind":"REMINDER_24H","enabled":true}}}
```

The operator must ensure that the configured names, language, components and
approval status match the authorized account, and update or disable entries when
their status changes. `enabled` is only a local allowlist flag; it is not a Meta
approval check. Meta still decides whether to accept the actual request. See
[Meta's template reference](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/message_templates/).
The live configuration is separate from the simulated catalog, and an empty
allowlist cannot send templates. Real credentials alone do not establish that these
workflows function: controlled authorized delivery and webhook tests remain open.
Do not mark the corresponding Linear issues Done until acceptance and reviews are
complete.

For the deployment sequence and callback setup, see [Meta deployment](meta-deployment.md).
