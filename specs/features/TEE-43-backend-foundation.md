# TEE-43: Backend foundation

Linear: https://linear.app/sumcap/issue/TEE-43 · Owner: Daniel (draft, PR #35), foundation by the maintainer's agent · Status: approved

## References

- Behavior: TEE-43 and TEE-39 acceptance criteria; [requirements.md](../requirements.md); [rgpd-tecnico.md](../../docs/engineering/rgpd-tecnico.md)
- Decisions: [ADR 0001](../../docs/engineering/adr/0001-backend-stack.md) (stack and layout), [data-model.md](../../docs/engineering/data-model.md) (schema)
- Rules: [review-rules.md](../../docs/engineering/review-rules.md), especially R-ARCH-*

## Acceptance criteria

- [ ] `./dev.sh` on a clean checkout installs dependencies, starts Postgres, applies migrations, loads fictional seed data and runs the API, the task worker and the web app, connected.
- [ ] The backend follows ADR 0001: Django 5.2 LTS, Postgres, DRF under `/api/v1/`, one error format, signed-in staff required by default.
- [ ] Every table in data-model.md exists with its constraints, and `makemigrations --check` is clean.
- [ ] Sensitive fields are encrypted at rest, and lookup works through blind indexes.
- [ ] Each domain app has service, selector, task and API modules whose contracts cover the confirmed requirements. Unbuilt operations raise `NotImplementedError` and their endpoints answer 501.
- [ ] Provider interfaces for Google Calendar, Meta messaging and Meta Ads exist with fake implementations used in development and tests.
- [ ] The web app calls the API through types generated from the OpenAPI contract (`src/api/`, never committed), with one working example.
- [ ] Lead intake works end to end as the reference feature: idempotent, consent-aware, and creates the contact and journey card.
- [ ] `npm run gate` runs frontend and backend checks; CI runs it with Postgres.
- [ ] No secrets in the repository; configuration comes from the environment; `.env.example` documents it.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | A configured environment | `GET /api/health` | 200 with database status `ok` | 2 |
| 2 | `SECRET_KEY`, `DB_PASSWORD` or an encryption key is missing or malformed | The app starts | It refuses to start with a message naming the variable | 2, 6 |
| 3 | A clean checkout with Docker, uv and Node on macOS, Linux or Windows | `./dev.sh` (Windows: `dev`) | Postgres, API (8000), worker and web (5173) run; Ctrl+C or closing the terminal stops the API, worker and web; Postgres keeps running for the next start until `./dev.sh stop` | 3 |
| 4 | The database already has data | `./dev.sh` again | Migrations and seed are skipped or idempotent; no duplicates | 3, 17 |
| 5 | A backend model change without its migration | `npm run gate` | The gate fails | 4 |
| 6 | No signed-in user | Any non-public endpoint | 401 in the shared error format | 5 |
| 7 | A request with invalid fields | Any endpoint | 400 with `error.code = "validation_error"` and per-field details | 5 |
| 8 | An unexpected server error | Any endpoint | 500 with a fixed message; no exception text or personal data in the response or logs | 5 |
| 9 | `APP_ENV` is not development | Dev auto-login is configured | The app refuses to start | 5 |
| 10 | The web app runs under `./dev.sh` | The page loads | The sidebar shows the signed-in staff member from `/api/v1/me`; an API failure shows a fallback label, not a crash | 7 |
| 11 | A contact with phone and email | It is saved | The database holds ciphertext; lookup by the same phone in another format finds it | 8 |
| 12 | A contact | A second journey card is created for it | The database rejects it | 8 |
| 13 | An appointment with `ends_at <= starts_at`, or a duplicate `client_request_key` | It is saved | The database rejects it | 9 |
| 14 | A channel identity | It is linked without a contact, or a second identity reuses the same external ID on the account | The database rejects it | 10 |
| 15 | A lead submission with an existing `(source, idempotency_key)` | It is saved | The database rejects it | 11 |
| 16 | An unbuilt operation | Its endpoint is called by a signed-in user | 501 `not_implemented` | 12, 13, 14, 15 |
| 17 | The fake providers | Tests call them | They behave like the interface promises without network access | 12, 13 |
| 18 | `./dev.sh` on an empty database | It finishes | Fictional contacts, cards in every stage, appointments and conversations exist | 17 |
| 19 | The landing form posts a valid lead with consent | `POST /api/v1/leads` | 201; one submission, one contact, one card in NOVO_CONTACTO, consent records; personal fields encrypted | 16 |
| 20 | The same lead is posted again with the same key | `POST /api/v1/leads` | 200 with the original result; nothing duplicated | 16 |
| 21 | The same key with a different payload | `POST /api/v1/leads` | 409 `idempotency_conflict`; nothing is stored or changed | 16 |
| 22 | Privacy terms not accepted, malformed JSON or a non-object body | `POST /api/v1/leads` | 400 in the shared error format; nothing stored | 16 |
| 23 | A phone that matches an existing contact | A lead arrives | A new contact plus a `DuplicateCandidate`; never an automatic merge | 16 |

## Checkpoints

0. PR #35 (Daniel's draft): kept as the base of the stack; the next checkpoints move and replace its code.
1. `tee-43/1-foundation-docs`: this spec, ADR 0001, data-model.md, architecture rules (docs)
2. `tee-43/2-django-scaffold`: `backend/` layout, settings from env, Postgres, custom user, health, pytest, ruff; remove FastAPI and committed artifacts (logic)
3. `tee-43/3-dev-sh`: `./dev.sh` (macOS, Linux) and `dev` (Windows) over one Node script, Docker Compose Postgres, `.env.example` (logic)
4. `tee-43/4-gate-ci`: backend checks and script tests in `npm run gate` and CI (logic)
5. `tee-43/5-api-core`: DRF, error format, auth default, `/api/v1/me`, dev auto-login, OpenAPI (logic)
6. `tee-43/6-crypto-audit`: encrypted fields, blind indexes, log masks, audit log (logic)
7. `tee-43/7-frontend-api`: generated client, Vite proxy, `/api/v1/me` in the sidebar (UI)
8. `tee-43/8-model-contacts-journey` (logic)
9. `tee-43/9-model-scheduling` (logic)
10. `tee-43/10-model-messaging` (logic)
11. `tee-43/11-model-campaigns` (logic)
12. `tee-43/12-integrations`: provider interfaces and fakes (logic)
13. `tee-43/13-service-contracts`: every service, selector and task (logic)
14. `tee-43/14-endpoints-crm`: Contactos and Jornada endpoints (logic)
15. `tee-43/15-endpoints-agenda-inbox`: Agenda, Mensagens and Campanhas endpoints, Meta webhook (logic)
16. `tee-43/16-lead-intake`: the reference feature and the backend guide (logic)
17. `tee-43/17-dev-seed`: fictional seed data (logic)

## Out of scope and open questions

- Sign-in UI and permissions beyond "signed-in staff" and the ADMIN-only CC field: TEE-7.
- Real Google and Meta calls: the feature issues (TEE-56, TEE-57) implement the provider interfaces.
- Production hosting, TLS and backups: OPS issues.
- Data model open questions: see [data-model.md](../../docs/engineering/data-model.md#open-questions-defaults-in-force-until-decided).
