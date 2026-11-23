# TEE-57: Live Meta Messaging & Unified Inbox

Linear: https://linear.app/elpesclinic/issue/TEE-57 · Owner: Luis / Yel · Status: approved

## References

- UI: `frontend-preview/#mensagens`, [design.md](../../design.md), [components.md](../../docs/design/components.md), [overlays.md](../../docs/design/overlays.md)
- Behavior: RF-12, RF-13, RF-14, RNF-03, RNF-05; builds on [TEE-8](TEE-8-contact-identities.md), [TEE-17](TEE-17-whatsapp-webhooks.md), [TEE-18](TEE-18-inbox-reads.md), [TEE-19](TEE-19-reply-and-send.md); rules `R-SECURITY`, `R-SECRETS`, `R-PROVIDER-WRITES`, `R-ARCH-LAYERS`, `R-ARCH-API`, `R-TOKENS`, `R-RESPONSIVE`, `R-A11Y`.

## Acceptance criteria

- [ ] `INTEGRATIONS=live` returns a real `MetaMessaging` client (`graph.facebook.com`, fixed HTTPS host, no redirects) using `META_ACCESS_TOKEN` (or `WHATSAPP_ACCESS_TOKEN` fallback) and `META_GRAPH_VERSION`, sending WhatsApp text and template messages and mapping provider failures honestly (`ProviderUnavailable` for 429/5xx/network/malformed, `ProviderRejected` for 4xx).
- [ ] Instagram (`object="instagram"`) and Messenger (`object="page"` `messaging` entries) webhooks are parsed, deduplicated, stored as inbound messages/events, and routed to active `ChannelAccount` rows; non-messaging Page changes (e.g. `leadgen`) are ignored by the messaging parser without breaking sibling events.
- [ ] Outbound `send_text` supports WhatsApp, Instagram, and Messenger accounts through `MessagingProvider` without changing the `send_message` idempotency or opt-out/window guarantees.
- [ ] Staff can classify an inbound message as an appointment reply (`CONFIRMED`, `CHANGE_REQUEST`, `CANCEL_REQUEST`) via `POST /api/v1/messages/<id>/classify` (`RF-14`); classification never modifies appointments or journey stages (`R-STATE-STAGE`).
- [ ] Frontend `src/api/messaging.ts` wraps all inbox endpoints through `src/api/client.ts` with React Query hooks, and `App.tsx` displays the live unread conversation count in the sidebar badge.
- [ ] `#mensagens` renders the responsive unified inbox matching `frontend-preview/#mensagens` with channel filters (`Todos`, `WhatsApp`, `Instagram`, `Messenger`), conversation list, message thread with delivery states, idempotent reply composer (`client_request_key`), manual contact linking, and appointment reply tagging.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | `MetaMessaging` with empty token | `send_text` is called | Raises `MetaNotConfigured` (`ProviderError`) before any network call | 1 |
| 2 | Configured `MetaMessaging` and valid Graph API 200 response | `send_text` or `send_template` is called | POSTs to `graph.facebook.com/{version}/{encoded_account_id}/messages` with Bearer auth and returns `SentMessage` | 1 |
| 3 | Graph API returns 401/403 or 400 | `send_text` is called | Raises `ProviderRejected` (never `ProviderUnavailable`) | 1 |
| 4 | Graph API returns 429, 500, network error, or missing message ID | `send_text` is called | Raises `ProviderUnavailable` so caller keeps message `PENDING` | 1 |
| 5 | `INTEGRATIONS=live` | `providers.messaging()` is called | Returns `MetaMessaging` (not `NotImplementedError`) | 1 |
| 6 | Signed Instagram DM or Messenger webhook payload | `process_webhook` runs | Creates `UNLINKED` identity, conversation, inbound message, increments unread | 2 |
| 7 | Messenger echo (`is_echo=true`) or `leadgen` change on `Page` object | Parser runs | Skipped safely; valid sibling messages still processed | 2 |
| 8 | Outbound send on Instagram or Messenger account | `send_message` runs | Calls provider with `provider=INSTAGRAM|MESSENGER` and marks `SENT` on confirmation | 2 |
| 9 | Signed-in staff classifying an inbound message against an appointment | `POST /api/v1/messages/<id>/classify` | Saves `appointment` + `appointment_reply`, audits action, leaves appointment state unchanged; rejects outbound messages or missing appointment | 2 |
| 10 | Frontend API client & `App` shell | Inbox hooks fetch/mutate and `useUnreadCount` resolves | Calls `/api/v1/conversations*`, updates sidebar unread badge, handles empty/error states | 3 |
| 11 | `#mensagens` route on desktop and 390px mobile | Staff filters by channel or selects a conversation | Matches reference layout, no horizontal overflow, keyboard navigable | 4 |
| 12 | Open conversation thread | Staff sends a reply, links an identity, or tags a reply | Prevents double-submit with stable `client_request_key`, shows delivery state, shows 24h window / opt-out notice | 5 |

## Checkpoints

1. `tee-57/1-live-whatsapp-client` (logic): spec + live `MetaMessaging` WhatsApp client (`providers.messaging()`)
2. `tee-57/2-instagram-messenger-webhooks` (logic): Instagram & Messenger parsers/sends + `classify_reply` (`RF-14`)
3. `tee-57/3-inbox-api-client` (logic): `src/api/messaging.ts` hooks + live unread badge in App shell
4. `tee-57/4-inbox-layout-list` (UI): `#mensagens` inbox layout, channel filters, conversation list
5. `tee-57/5-inbox-thread-compose` (UI): thread view, delivery states, idempotent reply composer & link/tag

## Out of scope and open questions

- **Lead Forms (`leadgen`) processing & Meta Ads insights** belong to Track 2 (`TEE-29` / `TEE-53`–`TEE-55`).
- **Automated 48h/24h reminders (`TEE-26`) and template catalog** wait for clinic-approved templates and `DEC-02`.
- **Conversation assignment UI** waits for multi-staff sign-in (`TEE-7`).
