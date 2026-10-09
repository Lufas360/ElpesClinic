# TEE-40: React app shell

Linear: https://linear.app/sumcap/issue/TEE-40 · Owner: João · Status: approved

## References

- UI: `frontend-preview/#dashboard`, [design.md](../../design.md), [components](../../docs/design/components.md), [overlays](../../docs/design/overlays.md)
- Behavior: TEE-40 acceptance criteria supplied by the user

## Acceptance criteria

- [ ] The React + TypeScript application runs locally, with installation, development and build instructions.
- [ ] The initial dashboard and navigation between pages work, using fictional data where needed.
- [ ] The UI follows the design contract and preview, and is checked on desktop and mobile.
- [ ] TypeScript, build and relevant tests pass.
- [ ] The feature spec and pull request reference TEE-40.
- [ ] Calendar, messaging and real metrics remain out of scope.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Dependencies are installed from the documented instructions | The developer starts the app | The app loads locally and renders the Dashboard as the main page | 1 |
| 2 | The app shell is open on desktop or mobile | The user reads the dashboard | The layout follows the design reference without document-level horizontal overflow | 1 |
| 3 | The dashboard is open | The user activates each page link by pointer or keyboard | Dashboard, Agenda, Mensagens, Jornada, Contactos and Campanhas are reachable | 1 |
| 4 | The app is open at a 390px viewport | The user navigates between pages | The bottom navigation remains usable and page content stays reachable | 1 |
| 5 | The app and reference are available | The capture command runs for a supported state | Matched desktop and mobile screenshots are saved for review | 2 |
| 6 | The app has no back-end | Dashboard and destination pages render | Only fictional or placeholder data is shown; no real calendar or messaging operation is implied | 1 |

## Checkpoints

1. App shell (PR #17) — Vite + React + TypeScript, test runner, `npm run gate`, responsive dashboard, app frame and six navigable destinations with placeholders (UI).
2. `tee-40/2-shots-harness` — `npm run shots` desktop/mobile capture workflow (logic).

The delivery plan was reconciled on 9 October 2026 with the maintainer's inspection, sign-off and instruction to incorporate the repair into PR #17. The original skeleton, dashboard and page-switcher slices form one app-shell checkpoint; the screenshot harness remains a separate checkpoint. This updates delivery scope, not the gate requirements.

### App-shell review scope

The dashboard includes the heading, statistics, example appointment and desktop follow-up list. The app frame includes the sidebar and mobile bottom navigation. The other five destinations are explicit placeholders; their future feature layouts are not part of this checkpoint.

Intentional reference differences: the primary action is “Ver agenda” and opens the demonstrative Agenda; the existing clinic/demo header and demo footer remain; the appointment footer explicitly labels example data. Reference contact cards, search and theme controls are deferred. Keyboard focus remains visible outside beveled actions. These differences were included in the inspected repair and its UI review.

## Out of scope and open questions

- Live API, authentication, Google Calendar, messaging, CRM workflows and production metrics.
- The hosting provider and production deployment target remain undecided.
