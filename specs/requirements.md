# Elpes Clinic — Requirements

Version 1.1 · 1 October 2026 · Team Elpes Lab · Scope: staff dashboard, campaign landing page and MVP integrations

This is the source of truth for Linear issues and feature specs: cite requirements by ID (`RF-xx`, `RNF-xx`). Version 1.0 (27 September 2026) is kept as [the original .docx](../docs/internal/Elpes_Clinic_Documento_Requisitos_Gestao_Projetos.docx). Version 1.1 adds the decisions from meeting 2 ([ata 2](../docs/internal/atas/ata-02.md)) and the project manager's decisions of 1 October 2026.

Requirements that still depend on a decision are marked **Conditional** and are not commitments.

## 1. Context and goal

Elpes Clinic wants to replace scattered administrative follow-up with one platform where staff receive leads, follow opportunities, view and manage appointments, and centralise conversations. The goal is less manual work, no unanswered contacts, and a clear next step for every prospective patient.

After the first client meeting (23 September 2026), the MVP is a responsive dashboard with Google Calendar, a unified WhatsApp/Instagram/Facebook inbox, a visual journey board, and lead capture from a new landing page and the existing website's forms. On 1 October 2026 the project manager added Instagram advertising to the MVP as one of its main features; the client had placed it after the MVP in meeting 2, so it needs reconfirmation. Newsoft remains the separate clinical system.

## 2. MVP scope

- Responsive internal dashboard, used heavily on phones.
- Contact base with one journey card per person.
- Google Calendar as the calendar shown and operated in the dashboard.
- Shared inbox for WhatsApp Business, Instagram and Facebook Messenger.
- Creating, changing and cancelling appointments, and recording attendance.
- Appointment confirmations and handling of replies and change requests.
- Instagram advertising: lead capture, campaign management and performance (pending client reconfirmation).
- New campaign landing page and integration of the existing website's forms.
- Simple activity and conversion summary; metrics to be agreed with the client.
- Individual sign-in, permissions, change history and backups.

## 3. Functional requirements

| ID | Area | Requirement | Priority | Status |
| --- | --- | --- | --- | --- |
| RF-01 | Contacts | Create or link a contact from the landing page, the website forms, Meta ad lead forms (RF-25) and any other confirmed lead source. | High | Confirmed |
| RF-02 | Contacts | Staff can create contacts manually. | High | Confirmed |
| RF-03 | Contacts | Each contact stores, when available: name, phone, email, Cartão de Cidadão number, address, source/campaign, entry date, service of interest and channel identities (WhatsApp number, Instagram and Facebook accounts). CC number and address are optional. | High | Confirmed |
| RF-04 | Contacts | Flag possible duplicates; never merge automatically on a matching name or phone alone. | High | Confirmed |
| RF-05 | Journey | A visual board where each contact has exactly one card, moved between stages, with a history of changes. A contact's service of interest is a field on the card; a new interest updates the same card. | High | Confirmed |
| RF-06 | Journey | The board has seven stages: Novo contacto, Pendência, Acompanhamento, 1ª consulta marcada, Faltou, Realizada, Desistiu. Automatic transition rules remain open (§6). | High | Confirmed |
| RF-07 | Journey | A card supports notes, a withdrawal reason, and follow-up tasks with a due date and owner. Staff can tell "clinic must reply" from "waiting for the patient", and overdue tasks are visible. | High | Confirmed |
| RF-08 | Calendar | Show the clinic's Google Calendar with desktop and mobile views, in Europe/Lisbon. | High | Confirmed |
| RF-09 | Calendar | Staff can create an appointment linked to the contact and to its Google event. | High | Confirmed |
| RF-10 | Calendar | Staff can reschedule and cancel appointments, keeping history and avoiding duplicates. | High | Confirmed |
| RF-11 | Calendar | Appointment states are Confirmado, Cancelado, Compareceu, Não compareceu and Expirado. Recording Compareceu or Não compareceu on the contact's **first consultation** moves the card from 1ª consulta marcada to Realizada or Faltou; this is the only automatic stage transition, and attendance on later appointments doesn't change the stage. Other rules stay open (§6). Google RSVP is never treated as attendance. | High | Confirmed |
| RF-12 | Messages | One inbox shows WhatsApp Business, Instagram and Facebook Messenger conversations, with channel, contact and pending/unread state. | High | Confirmed |
| RF-13 | Messages | Send an appointment confirmation through the approved channel, preferring WhatsApp where possible. | High | Confirmed |
| RF-14 | Messages | Confirmation replies and change requests are visible and linked to the appointment; free text never changes the calendar automatically. | High | Confirmed |
| RF-15 | Messages | 48-hour reminder that checks the appointment's current state just before sending. | Medium | Conditional (DEC-02) |
| RF-16 | Messages | Second reminder at 24 hours, following the late-booking, quiet-hours and opt-out rules still to be confirmed. | Medium | Conditional (DEC-02) |
| RF-17 | Landing page | A responsive campaign landing page with content and images approved by the clinic. | High | Confirmed |
| RF-18 | Landing page | The form collects name, phone and email (which fields are mandatory is open), validates accessibly, and creates or links the contact in the CRM. | High | Confirmed, details open |
| RF-19 | Website | The existing website's forms deliver leads to the CRM without disrupting the site. | High | Confirmed |
| RF-20 | Dashboard | The home panel shows pending work, relevant appointments and the activity/conversion indicators agreed with the client. | Medium | Confirmed, metrics open |
| RF-21 | Access | Individual accounts with staff and admin permissions. | High | Confirmed |
| RF-22 | Audit | Relevant changes to contacts, stages, appointments and messages keep enough history to reconstruct what happened. | High | Derived from backlog |
| RF-23 | Migration | Assess what can be exported from GT System and which data is kept, imported or discarded at cutover. | High | Confirmed (assessment) |
| RF-24 | Backups | Backup and restore of platform data. | High | Confirmed |
| RF-25 | Meta lead forms | Leads from Meta's native ad lead forms arrive in the CRM tagged with their campaign. Instagram lead forms are in scope; Facebook lead forms only if the clinic confirms it uses them. | High | Instagram: confirmed, pending client reconfirmation · Facebook: conditional (DEC-03) |
| RF-26 | Consent | Submitting the landing page form requires an explicit tick accepting the privacy terms. Store the policy version, timestamp and source with the contact. Marketing consent is a separate, optional tick. | High | Confirmed |
| RF-27 | Campaigns | The Campanhas screen shows leads and conversion by source and campaign. | Medium | Confirmed |
| RF-28 | Campaigns | Staff can create, edit, pause and set budgets for Instagram ad campaigns from the dashboard. | High | Confirmed, pending client reconfirmation |
| RF-29 | Campaigns | The Campanhas screen shows each Instagram campaign's spend, reach and clicks from Meta next to its leads and conversions. | High | Confirmed, pending client reconfirmation |

## 4. Non-functional requirements

| ID | Area | Requirement |
| --- | --- | --- |
| RNF-01 | Usability and mobile | The board, contact, inbox and agenda are usable on phones and make pending work easy to spot. |
| RNF-02 | Security and GDPR | Access is authenticated and authorised. Collect only the data needed, protect personal data, and support the retention, access and processing rules agreed with the clinic. |
| RNF-03 | Integrity and idempotency | Repeated webhooks, retries and temporary failures never silently create duplicate contacts, messages or appointments. |
| RNF-04 | Automation reliability | Confirmations and reminders use the current version of the appointment; cancellations and reschedules invalidate stale scheduled work. |
| RNF-05 | Observability | Integration, messaging and sync failures are visible to staff and recoverable. |
| RNF-06 | Backup and recovery | Backups exist, and a restore procedure is demonstrated before the first release with real data. |
| RNF-07 | Accessibility | Forms and critical actions support accessible navigation; the board has an alternative to drag-and-drop. |
| RNF-08 | Performance | Reproducible baselines for UI, API and jobs, with regression checks before the first release with real data. |
| RNF-09 | Sensitive identifiers | The Cartão de Cidadão number is encrypted at rest, shown only to roles that need it, kept out of logs and exports by default, and covered by the retention rules from TEE-42. |

## 5. Constraints and boundaries

- Newsoft keeps clinical information and its own agenda. The MVP doesn't depend on a Newsoft API or assume automatic sync between Newsoft and Google Calendar.
- Google Calendar is the calendar of record in the dashboard; the reconciliation rule with Newsoft is still open.
- Email isn't part of the first inbox; it may come later.
- AI is out of the MVP. The system never answers clinical questions automatically.
- Clinical-record replacement, prescriptions, billing, a native mobile app and public self-booking are out of scope.
- Final hosting depends on assessing the current website provider.
- The 48h/24h reminders come from the client's initial request, but the final policy needs reconfirmation (RF-15, RF-16).
- Instagram advertising (RF-25, RF-28, RF-29) requires the clinic's Meta Business account, and campaign management needs Meta app review for the Marketing API. Meeting 2 recorded the client placing Instagram ad campaigns after the MVP, so reconfirm with the client before those issues start.

## 6. Open decisions

| Decision | What must be settled |
| --- | --- |
| Google/Newsoft reconciliation | Who creates, changes and cancels in each system; which wins in a conflict; how stale data is handled. |
| Reminders | Whether 48h/24h stays; quiet hours, late bookings, opt-out and fallback on failure. |
| Stage automation | Automatic transition rules and who may correct a stage. |
| Landing page | Mandatory fields, final CTA, copy and authorised images. |
| Metrics | Exact definitions of "new contact", "pending", "withdrew", "attended" and the conversion formula. |
| GT System | End of access, export format and how much history to migrate. |
| Accounts and access | Ownership and permissions of the Google, Meta and WhatsApp accounts; coexistence or migration limits; Meta Marketing API access. |
| Hosting | Whether the current provider can run the dashboard, database, jobs, webhooks, logs, staging and backups. |
| Budget, owners and dates | Operating budget (including Meta ad spend), owners and a realistic first-release date. |

## 7. Release and acceptance

Release in increments, as agreed in meeting 2: the clinic should start using the MVP early with real data and steer what comes next. Each increment that touches real data first needs hosting, backups with a tested restore (RNF-06), sign-in (RF-21) and the GDPR basics (RF-26, RNF-02, RNF-09). A suggested first increment is contacts, the journey board and the landing page. Unattended confirmations and reminders also wait for the Google/Newsoft reconciliation (DEC-01), and replacing GT System waits for the migration decision (MIG-01).

The MVP is accepted when the full flow can be demonstrated with synthetic or authorised data:

1. A lead arrives from the landing page, the website or an Instagram ad.
2. The contact is created or linked and placed on the board.
3. Staff follow up and converse in the inbox.
4. An appointment is created or changed in Google Calendar.
5. A confirmation is sent and the reply or change request is handled.
6. Attendance is recorded and the journey updates.
7. Pending work, the agreed metrics and campaign results are visible.

WhatsApp, Instagram and Facebook Messenger are all in the first complete release; each connector can be built and validated separately.

## 8. Backlog mapping

| Area | Linear / backlog |
| --- | --- |
| Contacts and journey | CRM-01, CRM-02, CRM-03 |
| Calendar | DEC-01, CAL-01 to CAL-06 |
| Messages | MSG-01 to MSG-09, DEC-02 |
| Landing page and website | WEB-01 to WEB-04, DEC-03 |
| Campaigns and Instagram ads | DEC-03, DEC-04 (TEE-51), META-01 (TEE-50), ADS-01 to ADS-03 (TEE-53 to TEE-55) |
| Dashboard | REP-01 |
| Security, GDPR and access | SEC-01, ACC-01, RGPD-01 (TEE-42), RGPD-02 (TEE-48) |
| Quality and operations | QA-01, QA-02, OPS-01, OPS-02 |
| Migration and release | MIG-01, REL-01 |

## Sources

- The client's initial message about how Elpes Clinic works today.
- [Meeting 01 — decisions and evidence](../docs/internal/client-meeting-01.html), 23 September 2026.
- [Ata 2](../docs/internal/atas/ata-02.md), 24 September 2026.
- [Engineering plan](../docs/internal/engineering-plan.html), [backlog](../docs/internal/linear-tasks.md), [backlog page](../docs/internal/backlog.html) and [Week 1 plan](../docs/internal/week-one.md).
- Project manager decisions, 1 October 2026: contact fields, seven stages, attendance labels and first-consultation mapping, consent, Campanhas screen, Instagram ads in scope as a main feature, one card per person, incremental releases.
