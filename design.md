# Elpes Clinic design contract

Version 0.1 · 24 September 2026 · Linear [TEE-4](https://linear.app/sumcap/issue/TEE-4)

This is the implementation baseline for the current frontend preview, not a claim that all production workflows have been approved or implemented. Update this contract alongside design changes.

## Direction and sources

Use the typography, beveled actions, fine frames and subtle accent treatment from `luishenriques/PolymarketDashboard`. Use the clinic workflow references supplied on 24 September for screen composition: a compact sidebar, horizontal toolbars, dense opportunity cards, a month calendar and appointment details at the right. The user confirmed that the preview's modal styling is good; retain it.

White replaces the source's black surfaces. Greenish blue replaces orange. Avoid large decorative heroes in operational views. Use real working space for appointments, conversations and opportunities. The original palette comparison is a preview aid, not a production theme requirement.

Screenshot names, phone numbers, email addresses and other personal information must not become fixtures, examples or repository assets. The preview uses fictional records.

## Reference implementation

- [Preview HTML](frontend-preview/index.html)
- [Styles and tokens](frontend-preview/styles.css)
- [Demo interactions](frontend-preview/app.js)
- [Components and screen layouts](docs/design/components.md)
- [Allowed overlays](docs/design/overlays.md)

Run `python3 -m http.server 4173 --bind 127.0.0.1 --directory frontend-preview` from the repository root. Open `http://127.0.0.1:4173/#jornada` or `/#agenda`. No dependency installation or backend is required. Google Fonts requires a network connection; fallback fonts are declared.

The current preview stores edits only in memory. Refresh resets them. Calendar and messaging actions do not call external services. The fixed demonstration date is 24 September 2026, Europe/Lisbon.

## Tokens

| Role | Value | Use |
| --- | --- | --- |
| Canvas / panels | `#ffffff` | White application surfaces |
| Secondary surface | `#f8fbfa` | Workspace and subtle grouping |
| Main text | `#183c3c` | Headings and body |
| Muted text | `#607b7a` | Metadata and secondary labels |
| Primary accent | `#168b86` | Active controls, borders, highlights |
| Strong accent | `#0f756f` | Accent text |
| Border | `#168b8638` | Fine separators and frames |
| Accent wash | `#168b8610` | Selected and grouped surfaces |
| Inset glow | `#168b8614` | Restrained framed surfaces |
| Pending marker | `#aa8546` | Pipeline pendency |
| Missed marker | `#be6c6c` | Missed consultation |
| Attended marker | `#459579` | Completed attendance |
| Inactive marker | `#899697` | Withdrawn opportunities |

These are preview tokens. The accent and geometric E monogram are provisional; replace with verified brand assets when supplied. Semantic markers accompany text, never replace it. Verify text, state and focus contrast before production, including gradient actions.

### Dark theme

The author approved the preview's dark/orange palette for the theme toggle on 11 October 2026. It uses the same components and geometry. Map secondary surface to `#171312`, panel to `#151110`, text to `#ffffff`, muted text to `#b8b1ad`, accent to `#ff6200`, strong accent to `#ffad80`, border to `#ff8a4440`, wash to `#ff620014` and inset glow to `#ff62001a`; expose the appropriate CSS color scheme for native controls. The light theme keeps the existing tokens.

Filled appointment cards use a dedicated on-accent text token: white in light mode and dark panel text in dark mode. The latter intentionally improves small state/contact text readability over the preview's white-on-orange cards. Primary actions retain the reference's white text in both palettes through a separate action-ink token. Theme controls keep the reference's half-circle icon with a labeled action, visible focus and a 44px mobile target. Remember the user's explicit choice locally; storage being unavailable must not prevent changing the theme.

Use Chakra Petch for headings, navigation, numerical emphasis and actions. Use Space Grotesk for body, labels, fields and records. Default body size is 14px with 1.5 line height. Operational page titles are 25px desktop / 23px mobile; compact metadata is 10–12px. Production accessibility review should determine whether dense metadata needs enlargement.

Use 1px borders. Operational cards and controls use 3–4px radii. Navigation uses 4px. Primary and secondary action buttons retain an 8px diagonal cut at top left and bottom right. Avatars may use the beveled source shape or compact circular initials in dense rows. Do not replace everything with rounded pills.

## Layout and navigation

The six current areas are Dashboard, Agenda, Mensagens, Jornada, Contactos and Campanhas. Labels inside the page may be descriptive: Calendários and Oportunidades. Do not copy unrelated source navigation such as payments, subscriptions or AI.

Desktop: 208px sidebar, 56px top header, compact context strip, 22px horizontal content gutters. At 1024–1250px the sidebar is 180px. Below 1024px use the fixed bottom navigation. Reserve its height and device safe area so content remains reachable.

Keep toolbars close to the data. Tables, the seven-column calendar and pipeline scroll within their own containers on narrow screens; the document must not overflow horizontally. Avoid squeezing every pipeline stage into one viewport.

## Scope and decisions

Pipeline reference stages are Novo contacto, Pendência, 1ª consulta marcada, Faltou à 1ª consulta, 1ª consulta realizada and Desistiu. These reflect the supplied screenshots; final business meanings, transitions and attendance mapping remain decisions for CRM-02 / CAL-06. [Requirements v1.1](specs/requirements.md) now sets seven stages (RF-06) and the first-consultation attendance mapping (RF-11); this section and the preview will be updated to match in a separate design change.

Appointment state choices are Confirmado, Cancelado, Compareceu, Não compareceu and Expirado. `Compareceu` is the clearer Portuguese attendance label used instead of the screenshot's `Mostrado`. Appointment state and opportunity stage are separate; the preview does not automatically synchronize them. Google RSVP must not be interpreted as attendance.

Agenda events occupy every Lisbon date they overlap, including when they begin in the previous month. The end is exclusive. Later-day calendar tiles use the existing tile pattern with the label `Continuação`; the list contains one row with the original start, and details retain the original time. This deliberately extends the preview's start-day-only examples without changing the calendar geometry.

Preserve the scope in [specs/overview.md](specs/overview.md): Google Calendar, the three Meta messaging channels, lead journey, contacts and landing-page intake. No assumed Newsoft integration, clinical-record replacement, billing or AI.
