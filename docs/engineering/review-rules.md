# Review rules

G3 reviewers and human reviewers enforce these rules; see [workflow.md](workflow.md). A blocking finding must cite one ID from this file or from [lessons/](lessons). Rules are short so they stay enforceable. Maintainers own this file: propose changes in a PR, and promote a lesson here once it has proven stable.

## Always

### R-CORRECT: The change does what the spec says, without defects
Behavior must match the acceptance criteria in the spec or Linear issue and the reference for the checkpoint. A finding under this rule needs a concrete failure scenario (input or state → wrong result), not a hunch.

### R-SECURITY: No exploitable weakness
This includes injection, missing server-side authorization, trusting client input, unsafe HTML rendering, open redirects, SSRF from webhook or provider URLs, and missing webhook signature checks. Enforce permissions server-side ([SEC-01](../internal/linear-tasks.md)).

### R-SECRETS: Secrets stay out of the repository
No tokens, keys, OAuth credentials or `.env` values in code, fixtures, logs, screenshots, PR text or Linear. Read configuration from the environment. Commit only `.env.example`.

### R-PII: No real personal or patient data
Fixtures, tests, screenshots, seeds, logs and telemetry use fictional records only. Names, phone numbers, emails and messages from real people or the clinic's screenshots must not enter the repository ([design.md](../../design.md)). Log identifiers, not personal content.

### R-TESTS: Behavior ships with its tests
Each checkpoint that adds or changes behavior includes tests that fail without the change. Test from the user's perspective (inputs and visible results) and include at least one case off the happy path. Fixing a bug requires a regression test.

### R-CHECKPOINT: One checkpoint per PR
A PR covers exactly one planned checkpoint of one Linear issue. It contains no unrelated refactors, drive-by formatting or future checkpoints' code. Split anything else into its own branch.

### R-SCOPE: Stay inside the approved MVP
Don't add AI features, clinical records, prescriptions, billing, native apps, an email inbox, public self-booking or a Newsoft integration unless a Linear decision approves them ([specs/overview.md](../../specs/overview.md)).

## Domain

### R-ATTENDANCE: Google RSVP is not attendance
A calendar invite's response never sets attendance. Attendance and no-show are stored in our domain, linked to the Google event by its stable ID.

### R-STATE-STAGE: Appointment state and opportunity stage are separate
Changing one never silently changes the other. Any synchronization must follow the CRM-02 / CAL-06 decisions and be explicit and tested.

### R-PROVIDER-WRITES: Provider writes are honest and idempotent
Don't show success until Google or Meta confirms the write. Prevent double submission while it's pending. Reconcile ambiguous responses instead of retrying blindly. A retry must not create duplicate bookings or messages.

### R-TIME: Time is explicit
Store instants in UTC. Display them in Europe/Lisbon unless the record states another timezone. Tests use a frozen clock (reference date 24 September 2026).

## UI

### R-TOKENS: Use the design contract
Colors, type, radii, borders and spacing come from the tokens and rules in [design.md](../../design.md). Don't use ad-hoc hex values or fonts, and don't replace the beveled actions with rounded pills. Semantic colors always come with text.

### R-OVERLAYS: Only the approved overlays
Use the dialog, bottom sheet and detail panel patterns in [overlays.md](../design/overlays.md). Show at most one modal. Never use browser `alert` or `confirm`. Dialogs have an accessible name, a focus trap and focus restore.

### R-RESPONSIVE: Works on the phone
There's no horizontal page overflow at 390px. Tables, the calendar and the pipeline scroll inside their own containers. Content clears the bottom navigation and the safe area.

### R-A11Y: Keyboard and screen-reader basics
Every interactive element can be reached and operated by keyboard and has a visible focus state and a label. Dragging is never the only way to do something.

## Architecture

The stack and layout are fixed by [ADR 0001](adr/0001-backend-stack.md); the data model by [data-model.md](data-model.md).

### R-ARCH-STACK: Only the approved stack
No new framework, language, database, queue, HTTP client or state library without an ADR. Backend dependencies are added with `uv add` in `backend/`, frontend ones with `npm install`, and each new dependency is named and justified in the PR.

### R-ARCH-LAYERS: Each file does its own job
Backend code lives in the domain app it belongs to, in the file ADR 0001 assigns: writes and business rules in `services.py`, reads in `selectors.py`, HTTP in `api/`, background work in `tasks.py`. Views never query or save models directly, and models hold no business rules (keeping derived columns such as blind indexes in sync in `save()` is allowed). Development-only management commands that refuse production may write rows directly. Provider calls go only through the interfaces in `apps/integrations/`.

### R-ARCH-API: One API contract
Routes live under `/api/v1/` (only the `/api/health` probe sits outside), validate input with a serializer, and return the shared error format from `apps/core/errors.py`. Every endpoint requires a signed-in staff user unless it is listed as public in the spec. The contract (`backend/openapi.json`, `src/api/schema.d.ts`) is generated by `npm run api:schema` and never committed; schema warnings fail the gate. The frontend calls the API only through `src/api/`.

### R-ARCH-DATA: Schema changes are deliberate
Model changes come with their migration, follow [data-model.md](data-model.md), and update it when they change it. Migrations already on `main` are never edited. Fields marked sensitive use the encrypted field types in `apps/core/crypto.py` and never appear in logs.
