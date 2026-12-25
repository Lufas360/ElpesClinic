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

The app differs from the preview:

- The button at the top is "Ver agenda" instead of "Nova consulta": bookings are made there.
- The four numbers are links, with the meanings in [the spec](../../specs/features/TEE-32-dashboard.md). While a number isn't known it shows "…", and "—" if it can't be read.
- "A acompanhar" lists real tasks by date, with the missed marker on late ones, and stays on phones, where the preview hides it.
- The next appointment says whether Google has it, and "Ver na agenda" opens it there. The contact's name, a task and a card open the shared contact modal.

### Jornada / Oportunidades

Top view tabs, pipeline label, count, board/list switch, channel filter and sort. Each stage has a header with its name and count. Cards show the contact, interest, origin and last activity, followed by actions for contact detail, conversation and booking. The board scrolls horizontally. Changing the stage through the contact modal is the current keyboard-friendly alternative to dragging; drag and drop is not implemented in the preview.

The app differs from the preview:

- It has the seven stages of RF-06 and one card per contact, so the button is "Adicionar contacto" and the pipeline label is gone.
- The card's title is the contact and opens their record, so the preview's "Contacto" line and its first icon give way to "Responsável" and to "Mover". The icon for the conversation comes last, because only some contacts have one. A late task shows the missed marker and "Tarefa em atraso".
- The filters are "Origem" (every source, not only channels) and "Responsável". "Limpar filtros" appears after them once a filter or a search is on.
- Cards move by dragging, and the stage under the card is highlighted. "Mover" opens the shared dialog with the other stages, which is how it works by keyboard and on phones. Desistiu always asks for the reason there.
- On phones the icons are 44px.

Keep stage and column counts derived from visible records. Production must distinguish a person from their opportunities, including multiple interests for one person; the simple preview fixture model does not implement that domain model.

### Agenda / Calendários

View tabs, Today control, previous/next month controls, month label and month/list selector. Month view is a seven-column calendar with distinct today, outside-month and appointment states. Clicking an appointment opens the detail panel without losing calendar context.

The detail panel shows time, contact, owner, calendar, guests, room, origin and state. Missing data must be displayed honestly. Do not assume provider location, staff names or calendar synchronization from screenshot examples.

### Contactos

A searchable table rather than a gallery as the main view. Columns: name, interest, origin, activity and contextual actions. Selecting the contact opens the shared contact detail modal. Future full contact pages may use a field column, central conversation and related-appointments column, following the first screenshot; that page is not implemented in this preview.

The app adds to the preview:

- The source filter lists every source a contact can have, not only the three channels. Once a filter or a search is on, "Limpar filtros" appears beside it, or under the count on phones, where the filter shares one row with the count and the chosen source comes into view. On phones buttons and links are at least 44px high; form fields keep the preview's 40px.
- An empty result keeps the table header and the filter.
- While another page or filter loads, and from the first letter typed in the search, the rows before keep their place, dimmed to 60% and out of reach, and the count and the page say "A carregar…".
- After adding a contact, the list searches for their name and starts with them, whatever it showed before.
- The new-contact form asks for the source and the interest as well. Only the name is required, and the form says so.
- While any dialog is saving, its fields are dimmed to 70% and its buttons, the close button included, to 50%. Its shadow is the preview's, `0 10px 80px #183c3c20`.
- Without a connection a list says that it couldn't be read, and is read again when the connection is back.
- "Possíveis duplicados" is a second tab, with their number. Each pair is one framed block: what the two share and "São pessoas diferentes" on top, then both contacts side by side (one above the other on phones), each with "Manter" and its name. Both decisions ask first in the shared dialog, with the red marker on the button that decides.
- A saved change is confirmed in a notice above the table, as in the agenda, not in the preview's toast. It stays in view at the top of the window while the list is scrolled.
- After any change saved in the app, everything on screen is read again. The list also reads again when the window gets focus and every 30 seconds.
- Once any answer says that the session ended, everything shown is hidden at once. Once access is taken away, only what was refused is. The reason and "Tentar novamente" stay. An open dialog stays too, but in place of its contents it says "Sem acesso", the reason and "Tentar novamente", until it may be shown again. Then it is back as it was.
- The browser's Back leaves an open dialog first, as Escape does, and the page next, also when the page was opened straight from another site. The page stays scrolled as it was. A dialog that is saving stays. Before a reload, a closed tab or another site, the browser asks if something typed would be lost or is still being saved.
- A choice that is no longer offered, such as an interest retired while the form is open, stays in its select as "… (já não disponível)" until staff choose another. A form that is opened again after that calls it "Escolha anterior".

The shared contact modal keeps the preview's dialog (name, interest and origin, "Etapa da jornada", save) and adds to it:

- Three views behind one row of buttons, like the calendar's: Resumo, Tarefas e notas, Histórico. What was typed in one stays there while staff look at another. When the session ends the record is hidden too, and what was typed is there again afterwards.
- Resumo starts with the stage, owner and interest and their save button, as in the preview. Details, appointments and conversations follow. "Editar dados" replaces the content with the form, and the form goes back to it.
- Moving to Desistiu shows a required "Motivo" under the stage.
- When a colleague saved something else in a field being changed, the field says so underneath ("Alterado entretanto para: …").
- A late task has the missed marker and the words "Em atraso".
- Each appointment and conversation has its link on the right.
- It is longer than the preview's, so only its contents scroll: the title, the close button and the question about unsaved changes stay in sight. The new-contact dialog works the same way.
- "Nova tarefa" is folded until staff open it, so the notes stay near.
- It opens from the name in Contactos, "Ver contacto" in a conversation and "Abrir contacto" in an appointment. "Criar contacto", in a conversation without one, asks only for the name and then opens it.

### Mensagens

Conversation list and conversation pane. Preserve the channel and contact context. A reply box must visibly distinguish demo mode from real sending. Production must represent unsupported replies, expired messaging windows, delivery failure, assignment and pending response.

The open conversation starts at the top of its pane, as in the preview, however many there are: from 768px the list beside it is never taller than the window and scrolls by itself. On phones, a conversation that staff choose comes to the top of the screen.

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

The app's page shows numbers instead of the preview's landing-page study, which belongs to the public site (WEB-01):

- A period (Este mês, Mês passado, Últimos 90 dias) with its first and last day in words.
- Three totals in the dashboard's boxes, then a table like the one in Contactos: campaign, source, contacts, and how many booked and came, with their share. A campaign has a line for each source, in the words of Contactos, and an ad has "Meta" beside its name. People without a campaign are under "Sem campanha".
- With ads, the table also has the spend, reach, clicks and cost per contact of each one, once for all its lines, and a fourth total has the spend. "…" is a number that is on its way, "–" one that doesn't exist or is unknown. When Meta can't be read, a notice above the totals says so and the contacts stay.
- A line under the table says what is counted, and another one when Meta's numbers were read.
- Local tabs, as in Contactos: "Contactos por campanha" and "Anúncios na Meta". The second lists the ad campaigns with objective, state, budget and text actions (Editar, Pausar or Retomar, and "Gestor ↗", which opens that campaign in Ads Manager). A state has the design's marker beside its name.
- A new campaign, an edit, and the question before pausing or resuming use the shared dialog. Next to a daily budget it says the most it can spend in a week, because Meta treats it as an average.
- What only Ads Manager can do is a note under the table with a link. The text that ads need, so that contacts show their campaign, is folded below it.

The preview: landing-page content and intake preview. Publication, approved copy/images, privacy text and CTA require WEB-01. Do not expose implementation details in the public landing page. No public self-booking is implied.

## Links between pages

"Ver na agenda ↗" and "Abrir conversa ↗" lead to one appointment or conversation, from wherever it is named: the contact modal, the board's cards, the dashboard, the notifications and the notice after a booking.

- They are ordinary links with an address of their own, so they also open in another tab, and a reload shows the same.
- In a dialog a link leaves it first, like the close button, and asks about anything typed.
- What the link leads to is opened as if staff had chosen it there. If it isn't there any more, a notice says so, and nothing is chosen in its place.
- The header's search filters the page it is on: Agenda, Jornada or Contactos. The other pages have nothing to filter, so Enter opens Contactos with it. The field's tooltip says which.

## When the session ends

What Contactos does goes for every page and dialog: once any answer says that the session ended, nobody is named any more, and the reason stands in their place with "Tentar novamente". Where the shell names who is signed in, it says "Sem sessão".

- What was open or typed waits behind it: a dialog, an appointment's details, a reply being written, filters. It is back as it was once staff are signed in.
- The dialogs that are older than the shared one (the Google connection, "Sincronizar consultas", changing or cancelling an appointment, and those of Mensagens) keep their looks, but open, stay, close and give the focus back as it does.

## Required states before production

Every data view needs loading, empty, filtered-empty, error, retry, stale and permission-denied behavior. Every mutation needs pending, success and failure handling without duplicate execution. Current frontend fixtures demonstrate only a subset of these states.

Maintain visible keyboard focus, meaningful labels, reduced-motion support and reading order. On mobile verify bottom navigation clearance, internal scrolling, long names and open overlays. Production dialogs must trap focus and restore it to a meaningful trigger after rerenders; native dialog focus behavior alone does not guarantee this when the trigger was replaced.
