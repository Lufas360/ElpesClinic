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
| 2 | The app shell is open on desktop or mobile | The user reads the dashboard | The layout follows the design reference without document-level horizontal overflow | 2 |
| 3 | The dashboard is open | The user activates each page link by pointer or keyboard | Dashboard, Agenda, Mensagens, Jornada, Contactos and Campanhas are reachable | 3 |
| 4 | The app is open at a 390px viewport | The user navigates between pages | The bottom navigation remains usable and page content stays reachable | 3 |
| 5 | The app and reference are available | The capture command runs for a supported state | Matched desktop and mobile screenshots are saved for review | 4 |
| 6 | The app has no back-end | Dashboard and destination pages render | Only fictional or placeholder data is shown; no real calendar or messaging operation is implied | 2, 3 |

## Checkpoints

1. `tee-40/1-app-skeleton` — Vite + React + TypeScript, test runner and `npm run gate` (logic)
2. `tee-40/2-dashboard-shell` — responsive dashboard, app frame and desktop/mobile navigation (UI)
3. `tee-40/3-page-switcher` — six navigable destinations with placeholders (UI)
4. `tee-40/4-shots-harness` — `npm run shots` desktop/mobile capture workflow (logic)

## Out of scope and open questions

- Live API, authentication, Google Calendar, messaging, CRM workflows and production metrics.
- The hosting provider and production deployment target remain undecided.
