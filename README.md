# Elpes Clinic — project planning

Updated after the first client meeting, 23 September 2026.

- [Current internal HTML hub](docs/internal/index.html)
- [Updated delivery plan](docs/internal/engineering-plan.html)
- [Next team meeting agenda — Portuguese](docs/internal/team-meeting-agenda.html)
- [Meeting decisions and evidence](docs/internal/client-meeting-01.html)
- [Delivery backlog](docs/internal/backlog.html)
- [Structured backlog for Linear](internal/records/linear-backlog.json)
- [Scope v0.2](specs/overview.md)

## Run the app

You need [Docker Desktop](https://docs.docker.com/get-docker/) (running), [uv](https://docs.astral.sh/uv/) and Node.js 22 LTS (minimum 20.19.0). From the repository root:

```sh
./dev.sh        # macOS and Linux
dev             # Windows (cmd or PowerShell: .\dev)
```

Both launchers run the same script, `scripts/dev/dev.mjs`. Install uv with `brew install uv` on macOS or `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"` on Windows.

The first run creates `.env` with random development keys, starts Postgres in Docker, installs the backend (uv) and frontend (npm) dependencies, applies migrations and loads fictional data. It then runs everything until you press Ctrl+C:

| Service | URL |
| --- | --- |
| Web app (Vite) | http://127.0.0.1:5173/#dashboard |
| API (Django) | http://127.0.0.1:8000/api/health, and `/api/v1/` |
| Task worker | `manage.py db_worker`, no port |
| Postgres | 127.0.0.1:5433 (from `.env`) |

Keep `.env`: if you delete it, the next run makes new keys and the existing database and its encrypted data no longer open. Run `./dev.sh reset` to start over.

```sh
./dev.sh setup            # Set up only, without starting the servers (Windows: dev setup)
./dev.sh manage <command> # Any Django command, e.g. ./dev.sh manage makemigrations
./dev.sh stop             # Stop Postgres (Ctrl+C stops the rest and leaves it running)
./dev.sh reset            # Delete the local database and start from empty (asks first)
npm run gate              # All checks: frontend and backend (see AGENTS.md)
```

The stack is fixed by [ADR 0001](docs/engineering/adr/0001-backend-stack.md) and the schema by the [data model](docs/engineering/data-model.md). The app uses fictional data only.

## Frontend design preview

Run from the repository root:

```sh
python3 -m http.server 4173 --bind 127.0.0.1 --directory frontend-preview
```

Open `http://127.0.0.1:4173/#jornada` for the opportunity board or `/#agenda` for the calendar. This is a frontend-only study with fictional data and session-only changes; no live calendar, messaging or clinic systems are connected.

- [Design contract](design.md)
- [Components and layouts](docs/design/components.md)
- [Allowed dialogs and panels](docs/design/overlays.md)

## Delivery tracking

- [Messaging implementation and verification](docs/integrations/messaging-handoff.md)
- [Meta deployment and pending live acceptance](docs/integrations/meta-deployment.md)

- [Week 1 — owners and tasks](docs/internal/week-one.md)

The [Elpes Clinic Linear project](https://linear.app/sumcap/project/elpes-clinic-dashboard-and-landing-page-mvp-76597c62bd89) is in **TeenTitans**. The 38 handoff tasks were imported as **TEE-1 through TEE-38**, with 65 dependency links. The original handoff files retain their historical local references.

GitButler manages focused branches and dependent stacks. Hosting and live integrations are not configured yet. `RTK.md` was not found in the checked workspace locations; obtain it during onboarding.

## How we build: Checkpoints & Gates

Every change goes through small stacked checkpoints and review gates: tests, UI review, two adversarial reviews, then codeowner and maintainer approval. Start with the [workflow guide](docs/engineering/workflow.md). Agents start from [AGENTS.md](AGENTS.md).
