# Linear handoff — Elpes Clinic

Create a **new team** named **Elpes Clinic** (suggested key `ELP`, subject to availability). Do not place these tasks in an existing team. Create project **Elpes Clinic — Dashboard & Landing Page MVP** in that team. No live team, project or issues have been created by this task.

## Project description

Deliver a responsive clinic dashboard using Google Calendar, a unified WhatsApp Business/Instagram/Facebook inbox, and a Trello-style lead journey linked to messages, appointments and website/landing-page submissions. Build a new campaign landing page. Newsoft remains the separate clinical system; no automatic integration is assumed. Assess the existing website provider for hosting and lead capture. AI is deferred.

## Setup and sequencing

- Start all items in Backlog; move decision/access items to Ready when owners are assigned.
- Suggested milestones: Decisions & access; Foundation & intake; Calendar & channels; Connected workflow; Pilot.
- Use workstream names as labels. Priorities are proposed; do not invent assignees, due dates or estimates.
- Each implementation issue is one focused PR with its tests. Short stacks follow dependencies. Decision/operational issues may produce records rather than code.
- The keys below are local references, not actual Linear IDs. After creation, map them to real IDs and add native blocked-by relations.
- First triage: DEC-01, OPS-01, ACC-01, DEL-01, WEB-01 and MIG-01; approve DES-01 and CI-01 next.
- MSG-08 and MSG-09 are conditional on DEC-02. Native Meta lead-form ingestion is not promised: create its implementation issue only if DEC-03 confirms the need.
- If MIG-01 requires actual migration, add focused mapping/import/reconciliation issues before REL-01 can pass.
- Keep patients, raw screenshots, tokens and private contact details out of descriptions.

## DEC-01 — Agree Google Calendar and Newsoft booking reconciliation

**Workstream:** Decisions  
**Priority:** High  
**Suggested owner role:** Product + tech lead  
**Blocked by:** None  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Document where every booking/edit/cancellation is entered, responsible staff, conflict rules and handling of stale data. Google is the new dashboard calendar; no Newsoft synchronization is assumed.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## OPS-01 — Obtain website provider contact and assess hosting capability

**Workstream:** Hosting  
**Priority:** High  
**Suggested owner role:** Delivery + platform  
**Blocked by:** None  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Obtain provider identity/contact from Luis; record CMS, DNS control, runtime/database/worker support, HTTPS webhooks, staging, backups, logs, location, costs and support ownership. Produce compatible/not compatible/unknown assessment; no hosting commitment.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## ACC-01 — Inventory and authorize clinic-owned Meta and Google accounts

**Workstream:** Access  
**Priority:** High  
**Suggested owner role:** Integrations  
**Blocked by:** None  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Record asset owners and access status for Google calendars, Meta business/Page/Instagram and WhatsApp number/provider. Keep tokens outside issues. Identify approval, coexistence and history limitations.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## DES-01 — Approve dashboard UI contract and mobile reference flows

**Workstream:** Design  
**Priority:** High  
**Suggested owner role:** Design lead  
**Blocked by:** DEC-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Version exact tokens, shapes, components and all error/loading/empty states; review board, inbox, contact and calendar on desktop/mobile with synthetic data.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## DEL-01 — Establish specification and stacked-PR contribution rules

**Workstream:** Delivery  
**Priority:** High  
**Suggested owner role:** Tech lead  
**Blocked by:** None  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Add AGENTS/RTK guidance, spec and PR templates, ownership and one-feature-per-PR rules. Link real Linear IDs; define review/merged/validated/released separately.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## CI-01 — Implement baseline automated PR checks

**Workstream:** Delivery  
**Priority:** High  
**Suggested owner role:** Platform  
**Blocked by:** DEL-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Checks validate specs/issue links and relevant code/tests; run against stack parents; publish stable gate results; no privileged execution of untrusted code.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## SEC-01 — Implement staff sign-in and role permissions

**Workstream:** Foundation  
**Priority:** High  
**Suggested owner role:** Backend  
**Blocked by:** DEL-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Individual accounts and agreed staff/admin permissions enforced server-side; access-denied and revoked-session tests pass.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## CRM-01 — Create contact records and channel identities

**Workstream:** CRM  
**Priority:** High  
**Suggested owner role:** Product engineer  
**Blocked by:** SEC-01, DES-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Store minimum contact details, source, interest and channel identities; distinguish person from opportunity; shared phone/name alone cannot cause an automatic merge.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## CRM-02 — Implement the client journey board

**Workstream:** CRM  
**Priority:** High  
**Suggested owner role:** Product engineer  
**Blocked by:** CRM-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Approved stages render as cards with manual movement and history; keyboard/mobile alternative to dragging; exact stages confirmed from client workflow.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## CRM-03 — Add follow-up tasks and pending-response ownership

**Workstream:** CRM  
**Priority:** High  
**Suggested owner role:** Product engineer  
**Blocked by:** CRM-02  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Staff can assign next action/date and distinguish clinic response due from waiting for patient; overdue tasks are visible.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## CAL-01 — Connect the clinic Google Calendar account

**Workstream:** Calendar  
**Priority:** High  
**Suggested owner role:** Integration engineer  
**Blocked by:** ACC-01, DEC-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Authorize chosen calendars using minimum access; reconnect/revocation states visible; chosen account and calendar ownership documented.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## CAL-02 — Synchronize Google events into the dashboard calendar

**Workstream:** Calendar  
**Priority:** High  
**Suggested owner role:** Integration engineer  
**Blocked by:** CAL-01, SEC-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Initial/incremental reconciliation handles changed/deleted events, duplicate notifications and recovery; day/week/month views usable on mobile; timezone Europe/Lisbon.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## CAL-03 — Create a linked appointment from a contact

**Workstream:** Calendar  
**Priority:** High  
**Suggested owner role:** Product engineer  
**Blocked by:** CAL-02, CRM-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Staff books against agreed availability rules; Google event and CRM appointment linked with stable IDs; ambiguous writes recover without duplicate booking.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## CAL-04 — Reschedule a linked appointment

**Workstream:** Calendar  
**Priority:** High  
**Suggested owner role:** Product engineer  
**Blocked by:** CAL-03  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Changes update the linked Google event with explicit conflict handling and audit history; errors are visible; booking update emits a versioned event.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## CAL-05 — Cancel a linked appointment

**Workstream:** Calendar  
**Priority:** High  
**Suggested owner role:** Product engineer  
**Blocked by:** CAL-03  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Cancellation follows agreed Google behavior, preserves audit trail and emits invalidation; retries are safe and failures visible.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## CAL-06 — Record attendance and update the journey stage

**Workstream:** Calendar  
**Priority:** High  
**Suggested owner role:** Product engineer  
**Blocked by:** CAL-03, CRM-02  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Staff records attended/no-show; approved mapping updates the correct opportunity with history. Calendar RSVP is not treated as clinical attendance.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## MSG-01 — Prove WhatsApp Business send, receive and delivery events

**Workstream:** Messaging  
**Priority:** High  
**Suggested owner role:** Integration engineer  
**Blocked by:** ACC-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

On an authorized test number, validate official onboarding route, approved message, reply and delivery/failure events; document phone-app coexistence and migration limitations.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## MSG-02 — Build the shared conversation inbox

**Workstream:** Messaging  
**Priority:** High  
**Suggested owner role:** Product engineer  
**Blocked by:** CRM-01, DES-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Conversation list/detail, channel label, unread/pending state, contact linking and assignment work with contract fixtures; no patient data in fixtures.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## MSG-03 — Connect WhatsApp conversations to the shared inbox

**Workstream:** Messaging  
**Priority:** High  
**Suggested owner role:** Integration engineer  
**Blocked by:** MSG-01, MSG-02  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Inbound/reply flow and delivery failures visible in inbox; respect template/window/opt-out rules; duplicate events do not duplicate messages.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## MSG-04 — Connect Instagram conversations to the shared inbox

**Workstream:** Messaging  
**Priority:** High  
**Suggested owner role:** Integration engineer  
**Blocked by:** ACC-01, MSG-02  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Prove permissions and supported inbound/reply flow with actual authorized test accounts; show unsupported/expired reply state and history limitations.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## MSG-05 — Connect Facebook Messenger to the shared inbox

**Workstream:** Messaging  
**Priority:** High  
**Suggested owner role:** Integration engineer  
**Blocked by:** ACC-01, MSG-02  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Page messages arrive and replies are sent through authorized route; failures and duplicates handled. Comments/post publishing excluded unless separately agreed.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## MSG-06 — Send appointment booking confirmations

**Workstream:** Messaging  
**Priority:** High  
**Suggested owner role:** Integration engineer  
**Blocked by:** MSG-03, CAL-03  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Approved confirmation uses current booking details; retry/ambiguous-delivery safeguards prevent blind duplicate sends; reply visible in inbox.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## MSG-07 — Handle patient confirmation and change requests

**Workstream:** Messaging  
**Priority:** High  
**Suggested owner role:** Product engineer  
**Blocked by:** MSG-06, CAL-04  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Explicit confirmation recorded; change request becomes assigned task linked to appointment; free text does not silently alter bookings.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## DEC-02 — Confirm reminder timing and late-booking rules

**Workstream:** Decisions  
**Priority:** Medium  
**Suggested owner role:** Product  
**Blocked by:** None  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Original request specified 48h and 24h, meeting summary reconfirms booking confirmations only. Confirm reminder scope, quiet hours, late bookings, consent and fallback before enabling reminder tasks.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## MSG-08 — Implement stale-safe 48-hour reminders

**Workstream:** Messaging  
**Priority:** Medium  
**Suggested owner role:** Integration engineer  
**Blocked by:** MSG-06, CAL-04, CAL-05, DEC-02  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Once reminder scope approved, version/status checked immediately before send; cancellation/reschedule/race tests pass; failed dispatch visible.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## MSG-09 — Add the 24-hour reminder policy

**Workstream:** Messaging  
**Priority:** Medium  
**Suggested owner role:** Integration engineer  
**Blocked by:** MSG-08  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Approved second reminder obeys late-booking/quiet-hour/opt-out policy and current appointment version; tests cover both schedules.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## WEB-01 — Approve landing page content, imagery and CTA

**Workstream:** Landing page  
**Priority:** High  
**Suggested owner role:** Design + product  
**Blocked by:** None  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Collect clinic/procedure photos and usage permission, brand assets, copy, privacy text; decide CTA to WhatsApp/site/request booking and required versus optional fields.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## WEB-02 — Build the responsive campaign landing page

**Workstream:** Landing page  
**Priority:** High  
**Suggested owner role:** Frontend  
**Blocked by:** WEB-01, DES-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Approved page and CTA work on mobile/desktop; name/phone/email form has accessible validation; no unapproved patient imagery or clinical claims.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## WEB-03 — Connect landing-page submissions to CRM opportunities

**Workstream:** Lead intake  
**Priority:** High  
**Suggested owner role:** Backend  
**Blocked by:** WEB-02, CRM-02  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Server validation, abuse controls, consent record and available campaign attribution; repeated submission safely handled; success/error feedback and recoverable failures.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## WEB-04 — Connect existing website enquiry forms to CRM

**Workstream:** Lead intake  
**Priority:** High  
**Suggested owner role:** Integration engineer  
**Blocked by:** OPS-01, CRM-02  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Agree form/provider contract; a test enquiry creates or links contact/opportunity once, preserves source and records failures. Existing site remains operational.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## DEC-03 — Confirm native Meta lead-form intake scope

**Workstream:** Decisions  
**Priority:** Medium  
**Suggested owner role:** Product + integrations  
**Blocked by:** ACC-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Distinguish messaging ads, landing-page traffic and native Meta forms; record which capture routes are used and whether native lead-form connector is required.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## REP-01 — Implement agreed activity and conversion summary

**Workstream:** Dashboard  
**Priority:** Medium  
**Suggested owner role:** Product engineer  
**Blocked by:** CRM-02, CAL-06, MSG-02  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Approve minimal metrics first; dashboard reports pending work/upcoming appointments and agreed cohort counts without treating unknown outcomes as attendance.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## DEL-02 — Generate internal HTML delivery records

**Workstream:** Delivery  
**Priority:** Medium  
**Suggested owner role:** Platform  
**Blocked by:** CI-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Render issue/PR/check/dependency/performance data with source links and freshness; preserve reviewed meeting/decision records; no patient content or update loops.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## QA-01 — Add end-to-end journey and integration failure checks

**Workstream:** Quality  
**Priority:** High  
**Suggested owner role:** QA  
**Blocked by:** WEB-03, MSG-03, MSG-04, MSG-05, CAL-06, MSG-07  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Synthetic enquiry flows through board, conversation, appointment and outcome; replay/revocation/conflict/mobile/access checks pass; each feature also includes its own tests.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## QA-02 — Establish performance baselines and PR reporting

**Workstream:** Quality  
**Priority:** Medium  
**Suggested owner role:** QA + platform  
**Blocked by:** CI-01, CRM-02, CAL-02, MSG-02  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Agree representative load, collect reproducible UI/API/job baselines and per-PR comparisons; publish regressions in internal HTML; budgets calibrated before enforcement.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## OPS-02 — Configure staging deployment on the approved host

**Workstream:** Hosting  
**Priority:** High  
**Suggested owner role:** Platform  
**Blocked by:** OPS-01, CI-01, SEC-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Host suitability approved; isolated staging, secret management, HTTPS callbacks, jobs, logs and deployment rollback demonstrated. Existing website hosting is not automatically sufficient.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## MIG-01 — Decide GT export scope and cutover requirements

**Workstream:** Migration  
**Priority:** High  
**Suggested owner role:** Product + QA  
**Blocked by:** None  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Confirm access-end date, sample export, active-contact/future-booking needs and historical conversation feasibility; record retain/import/exclude decisions.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

## REL-01 — Complete pilot acceptance and operational handover

**Workstream:** Release  
**Priority:** High  
**Suggested owner role:** Delivery + QA  
**Blocked by:** QA-01, QA-02, OPS-02, MIG-01, DEC-01, REP-01  
**Status:** Backlog

**Acceptance criteria / completion evidence**

Client validates mobile/calendar/inbox/lead flow; approved migration work complete; restore and rollback demonstrated; Newsoft reconciliation owner named; prevent duplicate old/new reminders; support/cost owners documented.

**Delivery rule:** One focused outcome; implementation includes relevant automated tests and spec updates. Link the resulting PR/evidence to this issue.

