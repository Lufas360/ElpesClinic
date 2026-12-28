# Meta messaging deployment and deferred acceptance

## Delivery state

The inbox, identity association, assignment, reply handling, confirmation/reminder
jobs and failure follow-ups are implemented and tested offline. Real WhatsApp,
Instagram and Messenger account acceptance is pending. No credential, real patient
record or live delivery evidence is included. This delivery consolidates the
Messaging checkpoints; it excludes the superseded Java prototype and personal drafts.

## Deploy the application boundary

Use the project's normal deployment and staff sign-in. Apply migrations with
`uv run --frozen python manage.py migrate --noinput` from `backend/`, and run the
existing database worker with `uv run --frozen python manage.py db_worker` as a
supervised service. Build/serve the React app using the project's deployment
pipeline; route `/api/` to Django under the same public origin. This module does
not create another database, login system, deployment pipeline or OAuth onboarding UI.

Provide a public HTTPS origin with a valid certificate. The reverse proxy must
preserve the raw webhook request body and `X-Hub-Signature-256`, and supply the
trusted HTTPS forwarding header expected by production settings. Do not expose the
development auto-login, Django debug mode or a development server publicly.

The webhook remains necessary after deployment. Tokens allow outbound API requests;
they do not deliver incoming messages to the inbox. Meta sends incoming events to
the callback, which verifies and stores them; the database worker projects them
into conversation history. The frontend reads the authenticated application API.

## Environment and account provisioning

`.env.example` contains configuration names and empty/default values. Use deployment
secrets/environment variables for real values. Keep `.env`, keys, tokens and real
payloads out of commits, PR descriptions, screenshots and Linear.

| Setting | Meaning in this implementation |
| --- | --- |
| `APP_ENV=production`, `DEBUG=false` | Production security settings. |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Your host names and HTTPS frontend origins. |
| `SECRET_KEY`, `DB_*` | Existing application signing, database and encryption configuration; preserve encryption keys. |
| `DEV_AUTO_LOGIN_USER=` | Must remain empty in production. |
| `INTEGRATIONS=live` | Selects live adapters globally, including other integrations. Coordinate this with deployment owners. |
| `META_APP_SECRET` | Meta app secret used for callback signatures. |
| `META_VERIFY_TOKEN` | Your separately generated callback verification value, also entered in Meta. |
| `META_ACCESS_TOKEN` | Authorized WhatsApp token; legacy `WHATSAPP_ACCESS_TOKEN` is a fallback. |
| `META_PAGE_ACCESS_TOKEN` | Authorized Page token used for the implemented Instagram/Page and Messenger path; falls back to `META_ACCESS_TOKEN`. |
| `META_PAGE_ID` | Linked Facebook Page used as the Instagram Send API target. |
| `META_GRAPH_VERSION` | Explicit API version supported by the authorized app. The example's version must be checked before activation. |
| `MESSAGING_LIVE_WHATSAPP_TEMPLATES` | Empty by default; account-scoped enabled template JSON, described in the handoff. |

Create an active `ChannelAccount` database record for each authorized asset, using
its real provider and stable external ID. Credentials do not belong in this table.
Provision through an authorized operator's Django management shell; no account setup
screen is supplied by Messaging. The required provider/ID pairs are:

- `WHATSAPP`: WhatsApp phone-number ID, not the displayed telephone number or WABA ID.
- `INSTAGRAM`: professional Instagram account ID matching incoming webhook entries.
- `MESSENGER`: Facebook Page ID matching incoming webhook entries.

The operator can use `ChannelAccount.objects.update_or_create(provider=...,
external_account_id=..., defaults={"label": ..., "is_active": True})` after importing
`ChannelAccount` from `apps.messaging.models`. Review the intended asset before
executing this command. Unknown/inactive assets do not enter the inbox. Recipient
identities are created from accepted inbound events; link them to existing contacts
through the inbox rather than pre-creating patient records in fixtures.

The current Page-token configuration is deployment-wide, not a per-account token
vault. Do not assume it supports independent Pages with different credentials.
The Instagram client implements the Facebook/Page route on `graph.facebook.com`;
it does not implement the separate Instagram Login route on `graph.instagram.com`.
Confirm the authorized account route and permissions before enabling it.

## Configure Meta callbacks

For a deployed origin such as `https://clinic.example.invalid`, register these
application callbacks in the corresponding Meta products/objects:

| Channel | Callback path | Processing |
| --- | --- | --- |
| WhatsApp | `/api/v1/webhooks/meta/whatsapp` | WhatsApp messages and supported status events. |
| Instagram | `/api/v1/webhooks/meta/instagram` | Supported professional-account message events. |
| Messenger | `/api/v1/webhooks/meta/messenger` | Supported Page messaging events. |

Use the same configured verification token for the GET subscription challenge.
POST deliveries must carry the valid Meta signature; the callback is deliberately
public and does not use a staff session. Staff inbox/send endpoints still require
authentication. Subscribe the app to the authorized assets and required messaging
events in Meta; saving a callback URL alone does not subscribe an account. Do not
enable comment, campaign or lead handling as part of this Messaging setup.

Confirm current permissions, app roles/review and business requirements in the
official [Meta webhooks guide](https://developers.facebook.com/docs/graph-api/webhooks),
[Messenger quick start](https://developers.facebook.com/docs/messenger-platform/getting-started/quick-start)
and [Instagram messaging documentation](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/).
Review requirements and supported account routes can change. They have not been
validated for the clinic in this delivery.

## Activate later, with authorized test accounts

1. Keep the environment in simulation until the deployment owner confirms the
   authorized assets, permissions, credentials, applicable provider charges and app route.
2. Configure secrets, matching `ChannelAccount` records, HTTPS callbacks, asset
   subscriptions and the worker. Restart services after environment changes.
3. Configure exact approved WhatsApp template names/language and two body text
   parameters (date, time) per notification kind using the handoff. Local `enabled`
   does not verify approval. Meta may reject paused, disabled or unapproved templates.
4. On each channel, send a controlled inbound message, observe its persisted
   conversation, claim it as an authenticated staff user and reply. Record the
   supported outcome without equating API acceptance with delivery.
5. Replay a duplicate event; verify no duplicate message. Exercise permitted failure,
   revoked access and reply-window cases. Verify WhatsApp delivery/failure events and
   reminder opt-out/cancellation behavior using authorized fictional test data.
6. Store sanitized evidence and update the related Linear issues only when their
   acceptance requirements are met. Do not include tokens, real phone numbers,
   patient content or raw webhook bodies in evidence shared with the team.

Until these steps are performed, live validation stays pending. Existing local
history is persisted; importing a complete old provider history is not implemented.
Email, SMS and additional account routes require separate work.
