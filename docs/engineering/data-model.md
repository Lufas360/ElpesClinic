# Data model

The authoritative schema for the Elpes Clinic backend ([ADR 0001](adr/0001-backend-stack.md)). Django models follow this document; a change to one changes the other in the same PR (R-ARCH-DATA).

It revises the TEE-39 model (`docs/engineering/data-model/onda-model.json`) after two independent reviews against [requirements.md](../../specs/requirements.md), [review-rules.md](review-rules.md) and [rgpd-tecnico.md](rgpd-tecnico.md). The main changes are listed at the end.

## Conventions

- **Primary keys** are `UUIDField(default=uuid4)`.
- **Time**: every `DateTimeField` is a timestamptz stored in UTC. `created_at` and `updated_at` are automatic. `time_zone` columns default to `Europe/Lisbon` and only affect display.
- **Text** is NOT NULL with default `''` unless marked *null*.
- **Foreign keys** use `on_delete=PROTECT` unless stated. Nothing personal is deleted: erasure means anonymizing the contact ([rgpd-tecnico.md](rgpd-tecnico.md) §3).
- **Choices** are `TextChoices` stored as upper-case codes; their labels are the pt-PT UI copy.
- **Versioned rows** (`version`, default 1) are updated with compare-and-swap: `UPDATE … WHERE id = :id AND version = :v`, then `version + 1`. A mismatch is a 409 conflict, never a silent overwrite.
- **Sensitive fields** (🔒) are encrypted by the application with AES-256-GCM using `DB_ENCRYPTION_KEY` (`apps/core/crypto.py`). Fields that need lookup also store a 🔎 blind index: HMAC-SHA256 of the normalized value under a separate `DB_BLIND_INDEX_KEY`. Sensitive values never appear in logs, the admin list views or audit diffs.

## accounts

**User** (`AUTH_USER_MODEL`, extends `AbstractUser`; exists from the first migration)

| Column | Type | Notes |
| --- | --- | --- |
| `display_name` | Char(150) | |
| `role` | `Role`: STAFF, ADMIN | default STAFF ([rgpd-tecnico.md](rgpd-tecnico.md) §2) |
| `is_active` | Bool | inherited; users are deactivated, never deleted |

**GoogleCalendarConnection** (one per staff user; server-side OAuth grant)

| Column | Type | Notes |
| --- | --- | --- |
| `user` | OneToOne User | staff owner; protected from deletion |
| `google_subject` 🔒 | encrypted text | stable Google account ID; never sent to other staff |
| `account_email` 🔒 | encrypted text | account label for the owner, when needed |
| `refresh_token` 🔒 | encrypted text | offline grant; server-only, never serialized or logged |
| `grant_version` | UUID | rotates on authorization; prevents a late failure from invalidating a newer grant |
| `scopes` | Text | granted Google scopes |
| `state` | CONNECTED, RECONNECT_REQUIRED | provider access state |
| `connected_at` | DateTime | last successful authorization |
| `last_verified_at` | DateTime, null | most recent successful Google read |

**GoogleCalendarSelection** (private calendar choices for one connection)

| Column | Type | Notes |
| --- | --- | --- |
| `connection` | FK GoogleCalendarConnection | owner of this selection |
| `google_calendar_id` | Char(255) | unique within one connection |
| `label` | Char(120) | latest Google Calendar List label |
| `time_zone` | Char(64) | Google Calendar List time zone |

## contacts

**Contact**

| Column | Type | Notes |
| --- | --- | --- |
| `display_name` | Char(200) | trigram index for search |
| `phone` 🔒 | encrypted text, null | normalized to E.164 before encryption |
| `phone_index` 🔎 | Char(64), null | indexed, not unique (RF-04) |
| `email` 🔒 | encrypted text, null | lower-cased before encryption |
| `email_index` 🔎 | Char(64), null | indexed, not unique (RF-04) |
| `citizen_card` 🔒 | encrypted text, null | ADMIN only; every read writes an `AuditEvent` (RNF-09), so queries leave it in the database unless they name it |
| `address` 🔒 | encrypted text, null | only ADMIN changes it (rgpd-tecnico.md §2) |
| `source` | `LeadSource`: LANDING_PAGE, WEBSITE_FORM, META_LEAD_FORM, WHATSAPP, INSTAGRAM, MESSENGER, MANUAL, GT_IMPORT | first touch (RF-03) |
| `campaign` | FK Campaign, null | first touch |
| `first_request` | FK LeadSubmission, null | the form they came with, if any; part of the first touch, so a merge keeps that of whoever came first |
| `entered_at` | DateTime | entry date; differs from `created_at` for imports (RF-23) |
| `last_activity_at` | DateTime | when the contact was created. What pages show as "Última atividade", and retention (RGPD §3.1), is the latest of this and what happened with them: messages in linked conversations, appointments booked, moved, cancelled or attended (also in Google, if the change is synced, or the appointment imported, while it is still ahead), stage history, tasks, notes and consent decisions (`contacts.selectors.last_activity`). An appointment that expires or is exported, a sync that finds an old or cancelled event again, and a merge are not activity |
| `merged_into` | FK self, null | manual merges only (RF-04); always the contact that is still in the list, also after a second merge |
| `archived_at`, `anonymized_at` | DateTime, null | |
| `created_by` | FK User, null | |
| `version` | PosInt | |

Constraints: an anonymized contact has no phone, email, citizen card, address or blind indexes, and its `display_name` is the placeholder `Contacto anonimizado` (RGPD §3.1); `merged_into` is not itself. Indexes: `phone_index`, `email_index`, `last_activity_at` where not anonymized.

**ConsentRecord** (append-only, RF-26; a database trigger refuses every update and delete except one that only sets `ip_address` and `user_agent` to NULL, which is how anonymization erases the proof)

| Column | Type | Notes |
| --- | --- | --- |
| `contact` | FK Contact, null | |
| `lead_submission` | FK LeadSubmission, null | at least one of the two is set |
| `purpose` | PRIVACY_TERMS, MARKETING, MESSAGING | one row per decision; the latest per purpose wins. MESSAGING withdrawn or declined blocks inbox sends (TEE-19) |
| `decision` | GRANTED, DECLINED, WITHDRAWN | |
| `policy_version` | Char(20) | |
| `source` | LANDING_PAGE, WEBSITE_FORM, META_LEAD_FORM, STAFF | |
| `ip_address` 🔒, `user_agent` 🔒 | encrypted text, null | proof required by RGPD §5 |
| `recorded_by` | FK User, null | |
| `recorded_at` | DateTime | |

**DuplicateCandidate** (RF-04: flagged, never merged automatically)

| Column | Type | Notes |
| --- | --- | --- |
| `contact_a`, `contact_b` | FK Contact | stored ordered, `contact_a < contact_b`; the pair is unique |
| `reasons` | Array of PHONE, EMAIL, NAME, CHANNEL_IDENTITY | what the two share, up to date until staff decide |
| `state` | OPEN, NOT_DUPLICATE, MERGED | default OPEN |
| `kept` | FK Contact, null | who stayed: one of the pair when `state` is MERGED, otherwise null |
| `decided_by` | FK User, null | |
| `detected_at`, `decided_at` | DateTime, `decided_at` null | |

Merging (`contacts.services.resolve_duplicate`) can't be undone. Staff choose which contact stays and send the pair's version that their page showed. It adds the versions of both contacts and their cards, so a correction to any of them since then conflicts.

- Appointments, conversations, tasks, notes and lead submissions move to the contact that stays. It gets the details it lacks, and its first touch becomes that of whoever came first.
- Its card goes as far along the board as either was, with the time they got there, and gets an active owner and service if it has none. Desistiu stays only when it was their latest step; the merge itself (`source = MERGE`) is not a step of theirs.
- Consents and stage history can't change, so they stay with the other contact and are read together with this one (`contact_consents`, `card_history`, `last_activity`).
- An id that a page or a link still has reads the contact that stayed (`survivor`, looked up in the statement that reads the rows, because the next merge can come right after it; the record, which takes several, reads them all from one snapshot, `get_record`), and a booking, an import from Google or a new consent decision with it is for that one. Changes to the other one are refused.
- A merge locks the tables of Google connections and calendars first, so that nobody uses or adds one before it ends, then phones and emails, contacts, appointments and cards. A job or a consent that waited for it looks everything up again, after every merge (`follow_merge`).

## journey

**ClinicService**: the services a contact can be interested in.

| Column | Type | Notes |
| --- | --- | --- |
| `code` | Slug(50) | unique |
| `label` | Char(120) | |
| `is_active` | Bool | |

**JourneyCard** (replaces `opportunity`; exactly one per contact, RF-05)

| Column | Type | Notes |
| --- | --- | --- |
| `contact` | OneToOne Contact | created in the same transaction as the contact |
| `stage` | `JourneyStage`: NOVO_CONTACTO, PENDENCIA, ACOMPANHAMENTO, PRIMEIRA_CONSULTA_MARCADA, FALTOU, REALIZADA, DESISTIU | RF-06, in board order; default NOVO_CONTACTO |
| `stage_entered_at` | DateTime | |
| `service_of_interest` | FK ClinicService, null | a new interest updates this field (RF-05) |
| `owner` | FK User, null | |
| `withdrawal_reason` | Text | RF-07 |
| `version` | PosInt | |

Indexes: `(stage, stage_entered_at)`, `(owner, stage)`.

**StageHistory** (append-only, enforced by a database trigger)

| Column | Type | Notes |
| --- | --- | --- |
| `card` | FK JourneyCard | |
| `card_version` | PosInt | unique with `card` |
| `from_stage` | `JourneyStage`, null | |
| `to_stage` | `JourneyStage` | |
| `source` | MANUAL, LEAD_INTAKE, ATTENDANCE, IMPORT, MERGE | |
| `appointment` | FK Appointment, null | required when `source = ATTENDANCE` (RF-11) |
| `actor` | FK User, null | null for system changes |
| `reason` | Text | |
| `occurred_at` | DateTime | |

**FollowUp** (RF-07)

| Column | Type | Notes |
| --- | --- | --- |
| `contact` | FK Contact | |
| `title` | Char(200) | |
| `due_at` | DateTime | |
| `owner` | FK User | required |
| `waiting_on` | CLINIC, CONTACT | "clinic must reply" vs "waiting for the contact" |
| `state` | OPEN, DONE, CANCELLED | `completed_at` is set exactly when DONE |
| `completed_at` | DateTime, null | |
| `created_by` | FK User, null | NULL only for trusted system-created follow-ups; staff HTTP/service uses the authenticated active actor. Historical authors are preserved. |
| `version` | PosInt | |

Indexes: `due_at` where OPEN, `(owner, state, due_at)`, `(contact, state)`.

**Note** (CRM notes, not clinical records; R-SCOPE)

| Column | Type | Notes |
| --- | --- | --- |
| `contact` | FK Contact | |
| `author` | FK User | |
| `body` 🔒 | encrypted text | RGPD §1.2 lists follow-up notes |

## scheduling

**Calendar**

| Column | Type | Notes |
| --- | --- | --- |
| `google_calendar_id` | Char(255) | unique |
| `label` | Char(120) | |
| `time_zone` | Char(64) | default `Europe/Lisbon` |
| `is_active` | Bool | |
| `sync_token` | Text, null | Google incremental sync cursor |
| `last_synced_at` | DateTime, null | |

**Appointment** (only appointments made through the dashboard are stored; other Google events are read live, DEC-01)

| Column | Type | Notes |
| --- | --- | --- |
| `calendar` | FK Calendar, null | Clinic-calendar appointment; exactly one of this or `personal_connection` is set |
| `personal_connection` | FK GoogleCalendarConnection, null | Owner of a private primary-calendar appointment; never shared across staff |
| `google_subject_at_booking` 🔒 | encrypted text, null | Account identity snapshot for personal appointments; rejects writes after a different account reconnects |
| `personal_google_calendar_id` 🔒 | encrypted text, null | Stable primary calendar ID for personal appointments; compare with event ID to avoid cross-calendar collisions |
| `contact` | FK Contact | |
| `service` | FK ClinicService, null | |
| `created_by` | FK User | |
| `state` | `AppointmentState`: CONFIRMED, CANCELLED, ATTENDED, NO_SHOW, EXPIRED | RF-11; default CONFIRMED. Never derived from Google RSVP (R-ATTENDANCE) |
| `is_first_consultation` | Bool | the appointment whose outcome moves the card (RF-11), marked once Google has it; at most one per contact that isn't cancelled |
| `starts_at`, `ends_at` | DateTime | `ends_at > starts_at` |
| `time_zone` | Char(64) | default `Europe/Lisbon` |
| `client_request_key` | UUID | unique; makes create retries idempotent (R-PROVIDER-WRITES) |
| `google_event_id` | Char(255), null | unique per clinic calendar; personal event identity also includes account and calendar |
| `google_recurring_event_id` | Char(255), null | Google recurring-series ID for an occurrence; empty means verified one-off, null means legacy metadata not yet read |
| `personal_event_key` | Char(64), null, unique | Blind index of connection, Google account subject, calendar ID and event ID for a linked personal appointment |
| `google_etag` | Char(100), null | |
| `sync_state` | PENDING, SYNCED, FAILED, CONFLICT | SYNCED requires `google_event_id` |
| `sync_error` | Char(100), null | an error code, never provider text with personal data |
| `last_synced_at`, `cancelled_at` | DateTime, null | |
| `pending_change` 🔒 | encrypted JSON, null | Immutable reschedule/cancel or export intent: action, base version, actor, and target UTC range or calendar. Committed before the provider write; retries reconcile the same target before another write. |
| `booking_contact_name` 🔒 | encrypted text, null | Immutable original inline-contact input; null when booked against an existing contact UUID. Distinguishes retry input modes and preserves identity after the contact is renamed. Never returned by the API. |
| `version` | PosInt | |

Indexes: `(calendar, starts_at)` and `(personal_connection, starts_at)` including `ends_at` for the agenda range, `(contact, starts_at)`, `updated_at` where not SYNCED.

**AppointmentHistory** (append-only, RF-10, enforced by a database trigger)

| Column | Type | Notes |
| --- | --- | --- |
| `appointment` | FK Appointment | |
| `appointment_version` | PosInt | unique with `appointment` |
| `event_type` | CREATED, RESCHEDULED, CANCELLED, ATTENDANCE_RECORDED, EXPIRED, UPDATED_FROM_GOOGLE, EXPORTED_TO_GOOGLE | |
| `starts_at`, `ends_at`, `state` | snapshot after the change | |
| `actor` | FK User, null | |
| `reason` | Text | |
| `occurred_at` | DateTime | |

**NotificationJob** (confirmations and reminders; RF-13, RF-15, RF-16, RNF-04)

| Column | Type | Notes |
| --- | --- | --- |
| `appointment` | FK Appointment | |
| `appointment_version` | PosInt | the version it was planned for |
| `kind` | CONFIRMATION, REMINDER_48H, REMINDER_24H | reminders stay disabled until DEC-02 |
| `channel_identity` | FK ChannelIdentity, null | resolved at dispatch if empty |
| `due_at` | DateTime | |
| `state` | SCHEDULED, SENDING, UNKNOWN, SENT, CANCELLED, SUPERSEDED, FAILED | SENDING is an admitted attempt; UNKNOWN requires reconciliation, never blind resend |
| `message` | OneToOne Message, null | the message it sent |
| `requested_by` | FK User, null | |
| `attempts` | PosInt | |
| `error_code` | Char(100), null | |
| `dispatched_at` | DateTime, null | |

Constraints: unique `(appointment, kind, appointment_version)`; one SCHEDULED job per `(appointment, kind)`. Dispatch locks the row and sends only if the appointment's version still matches and its state is CONFIRMED; otherwise the job becomes SUPERSEDED.

SENDING and UNKNOWN prepare the messaging dispatch boundary. Both retain their
message/source and stay outside the due-SCHEDULED selector; the choices alone do
not implement dispatch or scheduling. The choice-only migration never rewrites
existing rows, including on reversal. Older code must not reinterpret unresolved
rows as scheduled retries.

## messaging

**ChannelAccount**

| Column | Type | Notes |
| --- | --- | --- |
| `provider` | WHATSAPP, INSTAGRAM, MESSENGER | |
| `external_account_id` | Char(100) | phone number ID, Instagram account ID or page ID; unique with `provider` |
| `label` | Char(120) | |
| `is_active` | Bool | |

Credentials live in the environment, never in the database.

**ChannelIdentity** (a person on one channel account; replaces `contact_channel_identity`)

| Column | Type | Notes |
| --- | --- | --- |
| `channel_account` | FK ChannelAccount | |
| `external_identity_id` | Char(200) | WhatsApp ID, IGSID or PSID; unique with `channel_account` |
| `display_handle` | Char(200) | |
| `contact` | FK Contact, null | the current link |
| `link_state` | UNLINKED, LINKED, NEEDS_REVIEW | LINKED exactly when `contact` is set |
| `linked_by` | FK User, null | |
| `linked_at` | DateTime, null | |
| `version` | PosInt | link and unlink history is in `AuditEvent` |

**Conversation** (one per channel identity)

| Column | Type | Notes |
| --- | --- | --- |
| `channel_identity` | OneToOne ChannelIdentity | the contact is reached through the identity |
| `external_thread_id` | Char(200), null | |
| `state` | OPEN, ARCHIVED | |
| `waiting_on` | CLINIC, CONTACT, NONE | RF-07, RF-12 pending state |
| `unread_count` | PosInt | shared by the team |
| `unread_revision` | PosBigInt | starts at 0; inbound/read services compare and advance it to prevent stale read acknowledgements |
| `assignment_version` | PosBigInt | starts at 1; claim/release commands compare and advance it so a stale staff view cannot overwrite a newer owner |
| `last_message_at`, `last_inbound_at` | DateTime, null | `last_inbound_at` decides between free text and a template on WhatsApp |
| `assigned_to` | FK User, null | current staff owner; only the requester can claim an unassigned conversation or release their own claim |

Indexes: `(state, last_message_at)`, `last_message_at` where unread, `(assigned_to, state)`.

**Message**

| Column | Type | Notes |
| --- | --- | --- |
| `conversation` | FK Conversation | |
| `channel_account` | FK ChannelAccount | copied from the conversation to scope `provider_message_id` |
| `direction` | INBOUND, OUTBOUND | |
| `kind` | TEXT, TEMPLATE, MEDIA, INTERACTIVE_REPLY, UNSUPPORTED | |
| `body` | Text | |
| `template_name` | Char(100), null | |
| `template_payload` | Encrypted JSON, null | Immutable outbound template language and parameters; idempotency compares the stored payload. |
| `media` | JSON, null | provider media IDs and MIME types, never files |
| `state` | RECEIVED, PENDING, UNKNOWN, SENT, DELIVERED, READ, FAILED | inbound messages are always RECEIVED; UNKNOWN means an outbound result needs reconciliation, never a blind resend |
| `provider_message_id` | Char(200), null | unique with `channel_account` |
| `client_request_key` | UUID, null | unique; required for outbound |
| `sent_by` | FK User, null | |
| `appointment` | FK Appointment, null | RF-14 |
| `appointment_reply` | CONFIRMED, CHANGE_REQUEST, CANCEL_REQUEST, null | set by staff; never changes the calendar (RF-14) |
| `error_code` | Char(100), null | |
| `sent_at` | DateTime | the ordering key |
| `provider_confirmed_at` | DateTime, null | |

Indexes: `(conversation, sent_at)`, `appointment`, `sent_at` where FAILED.

These safety fields prepare the later read/dispatch services; they do not themselves enforce
revision comparison or timeout handling. A schema downgrade maps UNKNOWN to PENDING with
`error_code=dispatch_outcome_unknown`, retaining the nonretryable ambiguity marker. Runtime
dispatch/recovery must honor that marker as well as UNKNOWN; rollback is not a resend instruction.

**MessageFollowUp** (messaging-owned source context for a Journey task)

| Column | Type | Notes |
| --- | --- | --- |
| `message` | OneToOne Message | One follow-up source per message, protected from deletion |
| `task` | OneToOne journey.FollowUp | Reuse the generic task; no parallel task system |
| `appointment` | FK Appointment | Appointment captured when the task was created |
| `reason` | CHANGE_REQUEST, CANCEL_REQUEST, DELIVERY_FAILURE | Historical source reason |

The source command locks Contact before Message/Identity and reuses the Agenda access boundary.
Matching retries return one task; changed appointment/reason/owner/deadline conflicts. Classification
and provider outcomes may later change, but do not silently rewrite this captured task context.

**NotificationFollowUp** (messaging-owned failed-notification work)

| Column | Type | Notes |
| --- | --- | --- |
| `job` | OneToOne scheduling.NotificationJob | Protected immutable failure source, including jobs without a Message |
| `task` | OneToOne journey.FollowUp, null | Existing shared task; NULL until creation succeeds or an eligible owner is available |
| `due_at` | DateTime | First detected failure + one hour, capped at appointment start; recovery cannot extend it |
| `error_code` | Char(100), null | Fixed safe operational creation/routing refusal |

created_at records the first durable detection of FAILED. Repeated work preserves
the source/deadline, including a persisted earlier-start clamp during refused recovery.
System tasks have no staff creator; active owner routing is
conversation owner, send requester, then booking creator. Manual and automatic
Message/Notification sources may share one Journey task. Source creation and DB
work enqueue are atomic with the failure outcome. UNKNOWN is not a failure.
Task-related Message writes and notification dispatch take Contact first, using
NO KEY UPDATE for that initial lock to permit identity-link FK key-share checks.

**MessageEvent** (delivery status from the provider)

| Column | Type | Notes |
| --- | --- | --- |
| `channel_account` | FK ChannelAccount | |
| `message` | FK Message, null | null until the outbound row is matched |
| `provider_message_id` | Char(200), null | |
| `event_key` | Char(200) | unique with `channel_account` |
| `event_type` | SENT, DELIVERED, READ, FAILED | |
| `error_code` | Char(100), null | |
| `occurred_at`, `received_at` | DateTime | |

**WebhookDelivery** (inbox of signed provider calls, so failures can be replayed; RNF-03, RNF-05)

| Column | Type | Notes |
| --- | --- | --- |
| `provider` | META_WHATSAPP, META_INSTAGRAM, META_MESSENGER, META_LEADGEN, GOOGLE_CALENDAR, WEBSITE_FORM | |
| `dedupe_key` | Char(255) | unique with `provider` |
| `payload` 🔒 | encrypted JSON | purged 30 days after processing |
| `state` | RECEIVED, PROCESSED, FAILED, IGNORED | |
| `attempts` | PosInt | |
| `error_code` | Char(100), null | |
| `received_at`, `processed_at` | DateTime, `processed_at` null | |

Only calls with a valid signature are stored (R-SECURITY).

## campaigns

**Campaign** (an ad's status, budget and numbers stay on Meta and are read from there: RF-28, RF-29)

| Column | Type | Notes |
| --- | --- | --- |
| `source_system` | LANDING_PAGE, WEBSITE, META | |
| `external_campaign_id` | Char(100), null | Meta's id; unique with `source_system`. A row appears when the app creates the campaign or first sees it in Meta's list, and then gets the leads that came before |
| `utm_campaign` | Char(150), null | unique with `source_system`. A form's link names its campaign with it: one of the form's own system or an ad on Meta, which comes first when `utm_source` is Meta or one of its sites, and never when it is anything else. An ad's link can also name it by `external_campaign_id` |
| `label` | Char(200) | for an ad, its name on Meta |
| `is_active` | Bool | for an ad, whether it runs. The links of the others work only while active; an ad's always do, because people click first and write later |
| `lost_changes` | JSON list | for an ad, the changes whose answer from Meta was lost, each with the old and new value of its fields. One is gone, and confirmed in the audit, once Meta shows all of it. A later change that Meta confirms settles what it sets itself: nothing is left to find out about a value that it replaced |

**AdCampaignRequest** (a new ad campaign that staff asked Meta for, kept from before it is sent: RF-28, R-PROVIDER-WRITES)

| Column | Type | Notes |
| --- | --- | --- |
| `id` | UUID | the key that the page chose, which Meta gets too: the same request again returns the same campaign |
| `asked` | JSON | name, objective and daily budget; the same key with other values is refused (409) |
| `campaign` | one-to-one Campaign, null | set once Meta has confirmed it, and then nothing is sent again. Until then the request can be repeated for six days from `created_at`, because Meta forgets its key after seven |

**LeadSubmission** (every form or Meta lead, before and after it becomes a contact; RF-01, RF-18, RF-19, RF-25)

| Column | Type | Notes |
| --- | --- | --- |
| `source` | LANDING_PAGE, WEBSITE_FORM, META_LEAD_FORM | |
| `source_form` | Char(100) | |
| `idempotency_key` | Char(200) | unique with `source` |
| `external_submission_id` | Char(100), null | Meta leadgen ID; unique with `source` |
| `payload_hash` | Char(64) | the same key with a different hash is refused (409) and nothing changes |
| `submitted_name` 🔒, `submitted_phone` 🔒, `submitted_email` 🔒 | encrypted text, null | |
| `submitted_service` | FK ClinicService, null | |
| `utm_source`, `utm_medium`, `utm_campaign`, `utm_content`, `utm_term` | Char(150), null | |
| `campaign` | FK Campaign, null | |
| `contact` | FK Contact, null | required once PROCESSED |
| `state` | RECEIVED, PROCESSED, NEEDS_REVIEW, FAILED | |
| `error_code` | Char(100), null | |
| `attempts` | PosInt | |
| `received_at`, `processed_at` | DateTime, `processed_at` null | |

Indexes: `received_at` where not PROCESSED, `(campaign, received_at)`, `contact`.

## core

**AuditEvent** (append-only, enforced by a database trigger; RF-22, RGPD §4.2)

| Column | Type | Notes |
| --- | --- | --- |
| `actor` | FK User, null | null for system actions |
| `action` | CREATE, UPDATE, LINK, UNLINK, MERGE, ANONYMIZE, CONSENT, VIEW_SENSITIVE, EXPORT | |
| `entity_type` | Char(50) | for example `contacts.contact` |
| `entity_id` | UUID | |
| `changes` | JSON | field names with old and new values; 🔒 fields and a contact's name are written as `"[REDACTED]"`. For a contact made with an id that the page chose, `request` is a keyed digest of what was asked, which tells the same request sent again from another one |
| `ip_address` | GenericIP, null | |
| `occurred_at` | DateTime | |

Indexes: `(entity_type, entity_id, occurred_at)`, `(actor, occurred_at)`.

The background job queue (`django-tasks`) adds its own tables.

## Changes from the TEE-39 model

| Change | Why |
| --- | --- |
| `opportunity` → `JourneyCard`, one-to-one with the contact, with `withdrawal_reason` | RF-05, RF-07 |
| `pipeline_stage` table → fixed `JourneyStage` choices | RF-06 fixes the seven stages and RF-11 refers to them |
| `booking_state` + `attendance` → one `state` with the five RF-11 values, plus `is_first_consultation` | RF-11, R-ATTENDANCE, R-STATE-STAGE |
| `staff_user` → Django's custom `User` with a role | RF-21; Django needs the user model from the first migration |
| `contact_point` and `contact_channel_identity` removed; the link lives on `ChannelIdentity` with a state | one place for each fact; TEE-8 link states |
| Composite and redundant `opportunity_id`/`contact_id` foreign keys removed | Django can't express composite foreign keys; they drift |
| Added `DuplicateCandidate`, `WebhookDelivery`, `AuditEvent` | RF-04, RNF-03, RNF-05, RF-22 |
| Unique keys for every provider ID and retry key; compare-and-swap versions | RNF-03, R-PROVIDER-WRITES |
| Encryption for phone, email, CC, address, notes, submissions, consent proof and webhook payloads | RNF-09, RGPD §1.2 |
| `PROTECT` everywhere instead of `CASCADE` | RF-22: history must survive |
| No clinical, billing, photo or campaign metric tables | R-SCOPE; Meta keeps budgets and metrics (RF-28, RF-29) |

## Open questions (defaults in force until decided)

1. **Which appointment is the first consultation?** Default: the service sets `is_first_consultation` when a card in NOVO_CONTACTO, PENDENCIA or ACOMPANHAMENTO gets an appointment and the contact has no ATTENDED or NO_SHOW appointment; staff can correct it. It does so when Google has the appointment, through the booking or a later export: a reservation that Google refused, or hasn't confirmed yet, isn't the first, and the next booking can be. A replacement after cancellation also qualifies while the card remains PRIMEIRA_CONSULTA_MARCADA, provided no active first consultation or recorded outcome exists.
2. **Does "Confirmado" mean booked or confirmed by the patient?** Default: booked and synced. The patient's reply lives in `Message.appointment_reply`.
3. **Retention of message bodies** (not listed in RGPD §1.2). Default: kept in plain text and anonymized with the contact.
4. **Budget level for RF-28.** Default: the campaign's own budget, daily when made here. Budgets of ad sets are changed in Ads Manager. No tables beyond `Campaign` and `AdCampaignRequest`.
