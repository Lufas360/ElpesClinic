# Building a backend feature

The stack and layout are fixed by [ADR 0001](adr/0001-backend-stack.md), the schema by [data-model.md](data-model.md) and the rules by [review-rules.md](review-rules.md) (R-ARCH-*). This page is the recipe. Lead intake is the worked example: copy its shape.

| Layer | Example |
| --- | --- |
| Endpoint and input validation | `backend/apps/campaigns/api/views.py` `LeadView`, `api/serializers.py` `LeadSerializer` |
| Business rule | `backend/apps/campaigns/services.py` `submit_lead`, which calls `apps/contacts/services.py` `create_contact` and `record_consent` |
| Tests | `backend/apps/campaigns/tests/test_leads.py` |

## Steps

1. **Find the contract.** The service, selector and endpoint for your feature probably exist already and raise `NotImplementedError("TEE-<n>")`, which the API answers with 501. Search for your issue number.
2. **Write the tests first** in `apps/<app>/tests/`, through the API where possible: the happy path, a validation error, a permission or 404 case, and a retry or conflict case for anything that writes.
3. **Implement the service**: keyword-only arguments, one `@transaction.atomic` for multi-row writes, `record_audit` for anything RF-22 cares about, compare-and-swap on `version` (raise `ConflictError` on mismatch), and providers only through `apps.integrations.providers`.
4. **Implement the selector** for reads, returning a queryset. Use `get_object_or_404` for single objects.
5. **Keep the view thin**: validate with a serializer, call one service or selector, serialize the result. No `.objects` and no `.save()` in views (a test enforces this).
6. **Regenerate the contract**: `npm run api:schema` writes `backend/openapi.json` and `src/api/schema.d.ts` (gitignored; `./dev.sh`, `npm run typecheck` and the gate also regenerate them). Schema warnings fail it, so name every response.
7. **Use it from the web app** through `src/api/`: add a hook to `src/api/queries.ts` (reads) or a mutation (writes) that calls the typed `api` client. Components never call `fetch`.
8. **Run `npm run gate`** before you commit.

## Things that are already decided

- **Errors**: raise `DomainError({"code": "...", "message": "..."})` for business rules, `ConflictError` for stale versions and reused keys, and Django's `Http404` via `get_object_or_404`. Never build error responses by hand.
- **Personal data**: phone, email, CC, address, notes, submissions, consent proof and webhook payloads are encrypted. Look contacts up by `phone_index`/`email_index` (see `contacts.selectors.find_by_phone`). Serializers must declare an encrypted field explicitly to show it. Never log personal values; use `mask_phone`/`mask_email` if you must refer to one.
- **Provider writes**: generate a `client_request_key` per user action, save the row as PENDING, call the provider, then mark it synced or failed. Retries reuse the key.
- **Background work**: put a `@task()` in `apps/<app>/tasks.py` that calls a service, and enqueue it with `.enqueue(...)`. `./dev.sh` runs the worker.
- **Time**: store UTC, show Europe/Lisbon, and freeze the clock in tests at 24 September 2026 (R-TIME).
- **Permissions**: endpoints require signed-in staff by default. Use `IsClinicAdmin` for ADMIN-only data. A public endpoint sets `permission_classes = [AllowAny]`, `authentication_classes = []` and a throttle, and must be listed as public in its spec.
- **Migrations**: `./dev.sh manage makemigrations <app>`, review the file, and update data-model.md in the same PR.
