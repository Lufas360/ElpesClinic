# Components and screen composition

Parent contract: [design.md](../../design.md). Current example: [frontend-preview](../../frontend-preview/index.html).

## Shared components

| Component | Contract |
| --- | --- |
| Application frame | White panels, 1px teal borders, quiet inset glow; ornamental corner ticks are decorative and ignore pointer events. |
| Sidebar item | Line icon, text, optional count; selected item has a left accent bar and pale fill. Accessible route links use `aria-current`. |
| Page heading | Compact title, one explanatory line and one primary action aligned right; stack on small screens. |
| View tabs | Thin active underline; view switches keep the data context. Use buttons for local views and links for routes. |
| Toolbar | Group filters and ordering; use explicit labels. Do not render an interactive-looking control with no action. |
| Primary action | 8px diagonal cuts, accent border/fill, short verb label; source-inspired 150ms hover and 1px active movement. |
| Secondary action | Same geometry with white fill and teal text. Destructive actions must have clear wording and a distinct semantic treatment. |
| Icon action | Accessible name, visible focus, hover state and tooltip/title; no meaning conveyed by icon alone. Increase small preview targets to at least 24px, preferably 44px for touch, before production. |
| Record card | Name is the main action; compact label/value rows and an action footer. Contact, conversation and booking are separate controls. No nested buttons. |
| Table | Readable header, subtle row separators, aligned columns; horizontal scrolling confined to the wrapper. |
| Badge | Thin border, pale accent fill, compact label. Pair semantic colors with state text. |
| Form field | Visible label, white fill, thin border and focus ring. Place errors beside fields and connect them with `aria-describedby`. |
| Toast | Short feedback for a completed action, `role=status`; no patient details. Errors requiring action remain visible near the affected control. |

## Screens

### Dashboard

Compact operational overview, counts, upcoming appointment and follow-up queue. Link each actionable record to the appropriate area. The preview counts are illustrative and independent of its small fixture list; production counts must use the same source and time window as drill-down results.

### Jornada / Oportunidades

Top view tabs, pipeline label, count, board/list switch, channel filter and sort. Each stage has a header with its name and count. Cards show the contact, interest, origin and last activity, followed by actions for contact detail, conversation and booking. The board scrolls horizontally. Changing the stage through the contact modal is the current keyboard-friendly alternative to dragging; drag and drop is not implemented in the preview.

Keep stage and column counts derived from visible records. Production must distinguish a person from their opportunities, including multiple interests for one person; the simple preview fixture model does not implement that domain model.

### Agenda / Calendários

View tabs, Today control, previous/next month controls, month label and month/list selector. Month view is a seven-column calendar with distinct today, outside-month and appointment states. Clicking an appointment opens the detail panel without losing calendar context.

The detail panel shows time, contact, owner, calendar, guests, room, origin and state. Missing data must be displayed honestly. Do not assume provider location, staff names or calendar synchronization from screenshot examples.

### Contactos

A searchable table rather than a gallery as the main view. Columns: name, interest, origin, activity and contextual actions. Selecting the contact opens the shared contact detail modal. Future full contact pages may use a field column, central conversation and related-appointments column, following the first screenshot; that page is not implemented in this preview.

### Mensagens

Conversation list and conversation pane. Preserve the channel and contact context. A reply box must visibly distinguish demo mode from real sending. Production must represent unsupported replies, expired messaging windows, delivery failure, assignment and pending response.

Appointment-reply handling extends the existing standard dialog (mobile bottom sheet),
without a new overlay design. Select a contact-linked appointment and explicit reply;
requests additionally show current-member assignment and a Lisbon deadline. The
preview's contact dialog is the geometry/field/action pattern reference: these new
task-specific fields and taller content are intentional additions, not an identical
preview workflow. Retain the same type, fine borders, surface tokens and beveled actions.
Dirty-form discard uses the existing red marker palette for its beveled outline and
the normal ink token for readable text, separate from the safe teal continue action.
Keep the warning text on its own row above a wrapping action group.
Read-only classification and task metadata use a compact group inside the existing
message bubble, preserving the task's original reason after a corrected classification.

Contact association reuses this Messaging dialog and discard pattern. Its intentional
new contents are a labeled search, a scrollable native radio group with contact names
and phone/email context, pagination, and an explicit association action. Search is a
filter, not a write. Header association controls use the existing secondary actions;
no Contacts screen redesign or automatic name/phone matching is implied.
Unlink uses a separate confirmation in the same shell, with the destructive marker
and explicit preservation copy. It removes one profile's association, not the
contact or conversation. Its action remains locked while the outcome is unknown.

### Campanhas

Landing-page content and intake preview. Publication, approved copy/images, privacy text and CTA require WEB-01. Do not expose implementation details in the public landing page. No public self-booking is implied.

## Required states before production

Every data view needs loading, empty, filtered-empty, error, retry, stale and permission-denied behavior. Every mutation needs pending, success and failure handling without duplicate execution. Current frontend fixtures demonstrate only a subset of these states.

Maintain visible keyboard focus, meaningful labels, reduced-motion support and reading order. On mobile verify bottom navigation clearance, internal scrolling, long names and open overlays. Production dialogs must trap focus and restore it to a meaningful trigger after rerenders; native dialog focus behavior alone does not guarantee this when the trigger was replaced.
