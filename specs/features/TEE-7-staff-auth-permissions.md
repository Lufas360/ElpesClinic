# TEE-7: Staff sign-in and role permissions (SEC-01)

Linear: https://linear.app/sumcap/issue/TEE-7 · Owner: Backend · Status: approved

## References

- Behavior: Linear `TEE-7` (`SEC-01`) acceptance criteria and 15 October 2026 reconciliation note; [requirements.md](../requirements.md) (`RF-21`, `RF-22`, `RNF-02`, `RNF-09`); [rgpd-tecnico.md](../../docs/engineering/rgpd-tecnico.md) §2 and §4.2.
- Foundation: [TEE-43-backend-foundation.md](TEE-43-backend-foundation.md), [ADR 0001](../../docs/engineering/adr/0001-backend-stack.md), [data-model.md](../../docs/engineering/data-model.md), [backend-guide.md](../../docs/engineering/backend-guide.md).
- Rules: [review-rules.md](../../docs/engineering/review-rules.md) (`R-CORRECT`, `R-SECURITY`, `R-SECRETS`, `R-PII`, `R-TESTS`, `R-ARCH-*`).

## Public endpoints (exception to default signed-in staff rule)

- `GET /api/v1/auth/csrf` — issues the `csrftoken` cookie for the sign-in flow (`AllowAny`, no session auth, throttled).
- `POST /api/v1/auth/login` — authenticates an individual active staff account into a Django session (`AllowAny`, no session auth, throttled, CSRF-enforced).

Every other route added by this feature requires a signed-in active staff account (`IsStaff`), and administrative routes require `ADMIN` (`IsClinicAdmin`).

## Acceptance criteria

- [ ] Active staff and admin accounts can obtain a CSRF cookie (`GET /api/v1/auth/csrf`), sign in (`POST /api/v1/auth/login`), inspect their session (`GET /api/v1/me`), sign out (`POST /api/v1/auth/logout`), and revoke all of their own active sessions (`POST /api/v1/auth/sessions/revoke`).
- [ ] Login rejects unknown users, wrong passwords, unusable passwords, and inactive accounts uniformly with `401 invalid_credentials` without enumerating accounts or leaking credentials; login enforces CSRF and rate limiting (`429 rate_limited`), and rotates the session key to prevent session fixation.
- [ ] Revoked sessions (after logout, session deletion, password change, self-revocation, admin revocation, or account deactivation — including if the account is later reactivated) are rejected with `401 not_authenticated` across protected endpoints.
- [ ] Only `ADMIN` accounts may list, create, update (role/display name/active state), or revoke sessions for individual staff accounts (`/api/v1/staff`); accounts are deactivated rather than deleted, self-lockout and removal of the last active `ADMIN` are refused, and every administrative write is audited.
- [ ] Server-side role enforcement blocks `STAFF` (`403 permission_denied`) on `ADMIN`-only sensitive actions: revealing or editing `citizen_card`, editing contact `address` (RGPD §2), exporting contact records (`POST /api/v1/contacts/export`, which excludes `citizen_card` by default and writes an `EXPORT` audit event), managing staff accounts, and reading the audit trail (`GET /api/v1/audit-events`).
- [ ] Demoting an active `ADMIN` to `STAFF` immediately takes effect on the next request (`403 permission_denied` on `ADMIN`-only routes).

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Anonymous caller | `GET /api/v1/auth/csrf` | 200 and `csrftoken` cookie is set | 1 |
| 2 | Active `STAFF` or `ADMIN` with valid credentials | `POST /api/v1/auth/login` (with CSRF) | 200 with `{id, username, display_name, role}`; session cookie works on `GET /api/v1/me`; pre-existing session key is rotated | 1 |
| 3 | Unknown username, wrong password, unusable password, or inactive account | `POST /api/v1/auth/login` | Uniform 401 `invalid_credentials` in shared error format; no session created | 1 |
| 4 | CSRF-enforced client without valid CSRF token | `POST /api/v1/auth/login` or `POST /api/v1/auth/logout` | 403 `permission_denied` in shared JSON error format | 1 |
| 5 | Repeated login attempts exceeding rate limit | `POST /api/v1/auth/login` | 429 `rate_limited` in shared error format | 1 |
| 6 | Signed-in staff member | `POST /api/v1/auth/logout`, then replay old session cookie on `/api/v1/me` and protected routes | Logout returns 200; replayed cookie returns 401 `not_authenticated` | 1 |
| 7 | Staff member signed in on two devices | `POST /api/v1/auth/sessions/revoke` on device A | Both device A and device B cookies immediately return 401 `not_authenticated` | 1 |
| 8 | Signed-in staff member whose password changes, session row is deleted, or account is deactivated (even if later reactivated) | Next request with old session cookie | 401 `not_authenticated` | 1 |
| 9 | `ADMIN` user | `GET/POST /api/v1/staff`, `PATCH /api/v1/staff/<id>`, `POST /api/v1/staff/<id>/revoke-sessions` | Creates/lists/updates accounts with password validation, audits each write without storing secrets, revokes target sessions on deactivation or explicit revoke; `DELETE` returns 405 | 2 |
| 10 | `ADMIN` tries to deactivate/demote themselves or the last active `ADMIN` | `PATCH /api/v1/staff/<id>` | 400 `DomainError`; admin access remains intact | 2 |
| 11 | `STAFF` user or anonymous caller | Any `/api/v1/staff` endpoint | 403 `permission_denied` for `STAFF`; 401 `not_authenticated` for anonymous | 2 |
| 12 | `STAFF` user | `PATCH /api/v1/contacts/<id>` with `address` or `citizen_card`, `POST /api/v1/contacts/<id>/citizen-card`, `POST /api/v1/contacts/export`, `GET /api/v1/audit-events` | 403 `permission_denied`; no audit event written for denied actions | 3 |
| 13 | `ADMIN` user | `POST /api/v1/contacts/export` and `GET /api/v1/audit-events` | Export returns 200 without `citizen_card` and writes an `EXPORT` audit event with actor and IP; audit list returns paginated events | 3 |
| 14 | Active `ADMIN` demoted to `STAFF` | Next request to an `ADMIN`-only endpoint | 403 `permission_denied` immediately | 3 |
| 15 | Revoked session cookie | Requests across all protected route families (accounts, contacts, journey, scheduling, messaging, campaigns, audit, schema) | 401 `not_authenticated` everywhere | 3 |

## Checkpoints

Single backend feature branch `tee-7/backend-auth-permissions` with three ordered commits (explicitly approved by the task author/requester on 26 November 2026 in batch mode because GitButler is not installed on this workstation; each slice remains cleanly separated by commit and can be split into stacked PRs if required at publish time):

1. **Auth & session revocation** (`logic`): this spec, `User.session_nonce` migration + `data-model.md`, CSRF/login/logout/self-revoke endpoints, login throttling, revoked-session tests.
2. **ADMIN staff accounts management** (`logic`): ADMIN-only `/api/v1/staff` list/create/retrieve/update + `/revoke-sessions`, last-admin and self-lockout guards, deactivation session revocation, audit trail.
3. **Sensitive actions RBAC & acceptance suite** (`logic`): ADMIN-only contact `address` edit (RGPD §2), audited contact export without `citizen_card` (`RNF-09`), ADMIN-only `/api/v1/audit-events`, cross-app 401/403/revoked-session acceptance suite.

## Out of scope and open questions

- Sign-in UI and logout controls in `src/`: separate frontend slice/issue.
- Clinical notes and clinical photographs in `rgpd-tecnico.md` §2: excluded from MVP (`R-SCOPE`).
- Implementing `TEE-58` stubs (`contacts.services.update_contact`, `reveal_citizen_card`, `resolve_duplicate`) and `TEE-48` (`anonymize_contact`): remain owned by their respective issues.
