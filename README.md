# Elpes Clinic — project planning

Updated after the first client meeting, 23 September 2026.

- [Current internal HTML hub](docs/internal/index.html)
- [Updated delivery plan](docs/internal/engineering-plan.html)
- [Next team meeting agenda — Portuguese](docs/internal/team-meeting-agenda.html)
- [Meeting decisions and evidence](docs/internal/client-meeting-01.html)
- [Delivery backlog](docs/internal/backlog.html)
- [Structured backlog for Linear](internal/records/linear-backlog.json)
- [Scope v0.2](specs/overview.md)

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

- [Week 1 — owners and tasks](docs/internal/week-one.md)

The [Elpes Clinic Linear project](https://linear.app/sumcap/project/elpes-clinic-dashboard-and-landing-page-mvp-76597c62bd89) is in **TeenTitans**. The 38 handoff tasks were imported as **TEE-1 through TEE-38**, with 65 dependency links. The original handoff files retain their historical local references.

GitButler manages focused branches and dependent stacks. Hosting, live integrations and production application implementation are not configured. `RTK.md` was not found in the checked workspace locations; obtain it during onboarding.

## How we build: Checkpoints & Gates

Every change goes through small stacked checkpoints and review gates: tests, UI review, two adversarial reviews, then codeowner and maintainer approval. Start with the [workflow guide](docs/engineering/workflow.md). Agents start from [AGENTS.md](AGENTS.md).
