# ADR 0001: Backend stack and structure

Status: accepted · Date: 2026-10-14 · Issue: TEE-43 · Decided by: maintainer

## Context

Three backend stacks were started in parallel: FastAPI (`backend/main.py`), Django (PR #35) and a Java module (PRs #18–#32). Features (TEE-56 Agenda, TEE-57 Mensagens, TEE-58 Jornada, TEE-7 sign-in, TEE-29 landing leads) need one foundation to build on, and the team needs as few open choices as possible.

## Decision

The backend is **Django**. Everything below is fixed; changing any of it needs a new ADR approved by the maintainer.

| Concern | Choice |
| --- | --- |
| Language and runtime | Python 3.13, dependencies managed with **uv** (`backend/pyproject.toml`, `backend/uv.lock`) |
| Framework | **Django 5.2 LTS** (supported until April 2028) |
| Database | **PostgreSQL 17**. Local and CI run it in Docker. No SQLite, not even for tests |
| HTTP API | **Django REST Framework**, all routes under `/api/v1/` (only the public liveness probe `/api/health` sits outside), JSON only |
| API contract | **drf-spectacular** generates `backend/openapi.json` and **openapi-typescript** generates `src/api/schema.d.ts` from it (`npm run api:schema`). Both are generated, never committed: `./dev.sh`, `npm run typecheck`, `npm run build` and the gate regenerate them. The frontend calls the API with **openapi-fetch** and **TanStack Query** |
| Background jobs | **django-tasks** with the **django-tasks-db** backend: the queue is a Postgres table, a worker process runs it. No Redis, no Celery |
| Authentication | Django sessions and CSRF on the same origin. Every endpoint requires a signed-in staff user unless it is explicitly public (lead intake, provider webhooks, health) |
| Sensitive fields | Application-level AES-256-GCM with a key from `DB_ENCRYPTION_KEY`, plus an HMAC blind index where lookup is needed (see [data-model.md](../data-model.md)) |
| Time | Stored in UTC (`USE_TZ = True`), shown in `Europe/Lisbon` |
| Tests | **pytest** + **pytest-django** against Postgres |
| Lint and format | **ruff** (lint and format) |
| Local start | `./dev.sh` starts Postgres, the API, the task worker and the Vite app |

## Structure

```
backend/
  manage.py  pyproject.toml  uv.lock
  config/            settings, root urls, wsgi/asgi
  apps/
    core/            base model, errors, permissions, crypto, audit log, health, dev tools
    accounts/        StaffUser (the custom user model) and roles
    contacts/        contacts, contact points, consent, duplicates
    journey/         clinic services, pipeline stages, opportunities, stage history, notes, follow-ups
    scheduling/      calendars, appointments, appointment history, reminder jobs
    messaging/       channel accounts and identities, conversations, messages, provider events
    campaigns/       campaigns and lead submissions
    integrations/    provider interfaces (Google Calendar, Meta messaging, Meta Ads) and their fakes
```

Every domain app has the same files, and code goes in the one that matches its job:

| File | Holds | May import |
| --- | --- | --- |
| `models.py` | Tables, constraints, `TextChoices`, and keeping derived columns (such as blind indexes) in sync in `save()`. No business rules | `core` |
| `selectors.py` | Read queries, returning querysets or plain data | models of any app |
| `services.py` | Every write and business rule, as keyword-only functions with type hints, wrapped in `transaction.atomic` when they touch more than one row | selectors, models and services of any app, `integrations` interfaces |
| `api/serializers.py` | Request validation and response shape, nothing else | models |
| `api/views.py` | HTTP only: validate, call one service or selector, serialize | serializers, services, selectors |
| `api/urls.py` | Routes, included under `/api/v1/` | views |
| `tasks.py` | Background tasks that call services | services |
| `admin.py` | Django admin registration for support use | models |
| `management/commands/` | Development tools such as `seed_dev`; they may write models directly and must refuse `APP_ENV=production` | anything |
| `tests/` | pytest tests for that app | anything |

## Consequences

- PR #35's root-level `api/` app and `backend/` project move into this layout. `backend/main.py` (FastAPI) is deleted.
- The Java messaging work (TEE-8, TEE-17, TEE-18, TEE-19) is rewritten into `backend/apps/messaging/` and `backend/apps/integrations/`.
- The concrete rules reviewers enforce are in [review-rules.md](../review-rules.md) under Architecture.
