# TEE-36: Configure staging deployment on the approved host (OPS-02)

Linear: https://linear.app/sumcap/issue/TEE-36 · Owner: Daniel Ribeiro · Codeowner: Luis Henriques (`@Lufas360`) · Status: approved

## References

- Behavior: Linear `TEE-36` (`OPS-02`) acceptance criteria; [requirements.md](../requirements.md) (`RNF-02`, `RNF-05`, `RNF-06`, `RNF-09`); [rgpd-tecnico.md](../../docs/engineering/rgpd-tecnico.md) §1.1 (TLS 1.3, HSTS, safe ciphers, HTTPS callbacks), §1.2 (encryption keys via env), and §4.1 (log sanitization).
- Architecture: [ADR 0001](../../docs/engineering/adr/0001-backend-stack.md) (Python 3.13, Django 5.2 LTS, Postgres 17, `django-tasks-db` `db_worker`, no Redis/Celery), [workflow.md](../../docs/engineering/workflow.md).
- Rules: [review-rules.md](../../docs/engineering/review-rules.md) (`R-CORRECT`, `R-SECURITY`, `R-SECRETS`, `R-PII`, `R-TESTS`, `R-ARCH-*`).

## New dependency justification (`R-ARCH-STACK`)

- `gunicorn` added via `uv add gunicorn` in `backend/`: production WSGI server for Django's existing `config.wsgi:application` so staging never runs `manage.py runserver`. No framework, database, queue, HTTP client, or state library is added.

## Acceptance criteria

- [ ] Isolated staging stack runs with production parity (`APP_ENV=production`, `DEBUG=false`, `INTEGRATIONS=live`, Postgres 17, `gunicorn`, `manage.py db_worker`, Nginx reverse proxy) on any approved Linux Docker host without modifying the clinic's existing website hosting.
- [ ] Zero-downtime Blue/Green deployment switches traffic atomically between isolated `blue` and `green` slots (`web` + `api`), runs migrations before cutover, validates `/api/health` and SPA `/` on the inactive slot before switching, ensures only one `db_worker` runs for the active slot, aborts without cutover on slot health failure, and automatically rolls back on post-cutover edge failure.
- [ ] Explicit rollback (`rollback.sh` and `workflow_dispatch` rollback action) restores the previous warm slot and hands off `db_worker` cleanly.
- [ ] Secret management keeps all secrets outside Git (`R-SECRETS`): staging secrets live only in GitHub Environment `staging` and dedicated deploy-user-owned `0600` `/srv/elpes-staging/staging.env` (with non-secret `STAGING_PUBLIC_URL` stored as a GitHub Environment variable), validated fail-closed (including file mode `0600`/`0400`) by `deploy/scripts/validate-env.sh`.
- [ ] Edge Nginx enforces TLS 1.3, `Strict-Transport-Security: max-age=63072000; includeSubDomains; preload`, safe ciphers, canonical HTTP→HTTPS redirect using `${ELPES_SERVER_NAME}` (rejecting unmatched hosts with `444` / `ssl_reject_handshake on;`, with ACME HTTP-01 exception), HTTPS webhook/OAuth callback routing (`/api/v1/webhooks/meta/...`, `/api/v1/google-calendar/oauth/callback`), single trusted `X-Forwarded-For` (`NUM_PROXIES=1`), log rotation, and RGPD-safe access logs that omit query strings (`$uri`, no `$args`).
- [ ] GitHub Actions CI/CD (`.github/workflows/cd-staging.yml`) runs the full `G1` behavior gate before building and pushing immutable SHA-tagged GHCR images and deploying to `staging` over SSH with pinned `known_hosts` (never `StrictHostKeyChecking=no`).
- [ ] Automated tests in `scripts/deploy/blue-green.test.mjs` (executed by `npm run gate`) verify slot transitions, cutover/abort/rollback behavior, secret validation, Nginx security/RGPD rules, and workflow hardening.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Clean staging env template and Dockerfiles | Docker images are built (`api` + `web`) | Non-root runtime images build cleanly; OpenAPI types generate during build without committed artifacts; no `.env` or secrets enter build context | 1 |
| 2 | Edge and slot Nginx configs | Static security and `nginx -t` checks run | TLS 1.3 only, HSTS preload header, GCM/Poly1305 ciphers, no `$request`/`$args` in access logs, single trusted `X-Forwarded-For`, `/api/v1/` and `/api/health` proxy intact | 1, 4 |
| 3 | Missing, placeholder, or non-production env vars (`APP_ENV=development`, `DEBUG=true`, `DEV_AUTO_LOGIN_USER` set, identical encryption keys) | `validate-env.sh` runs | Exits non-zero naming the offending rule before any container starts | 2, 4 |
| 4 | Active slot is `blue` (or initial empty state) | `deploy-blue-green.sh` runs with new SHA | Pulls/uses SHA image, runs `migrate --noinput`, starts `green` `api`+`web`, verifies health, writes atomic upstream, validates `nginx -t` and reloads `proxy`, verifies edge health, stops `worker-blue`, starts `worker-green`, writes release state | 2, 4 |
| 5 | Inactive slot fails `/api/health` before cutover | `deploy-blue-green.sh` runs | Aborts before touching Nginx upstream, stops failed slot, keeps live slot and active worker untouched | 2, 4 |
| 6 | Edge verification fails after upstream reload | `deploy-blue-green.sh` runs | Automatically restores previous slot upstream, reloads Nginx, keeps previous worker active, exits non-zero | 2, 4 |
| 7 | `green` is active with `blue` recorded as previous release | `rollback.sh` runs | Verifies `blue` slot health, atomically restores upstream to `blue`, hands off `db_worker` back to `blue`, updates release state; refuses rollback if no previous release exists | 2, 4 |
| 8 | `.github/workflows/cd-staging.yml` and `.github/workflows/ops-verify.yml` | Policy tests inspect YAML | Least-privilege permissions, `cancel-in-progress: false` for staging deploy, `gate` → `build-and-push` → `deploy-staging`, `environment: staging`, immutable SHA tags, pinned `known_hosts`, manual rollback job | 3, 4 |
| 9 | Local Docker Compose staging simulation | Real `blue` → `green` → rollback to `blue` runs | Live HTTP edge serves `blue`, switches cleanly to `green` with HTTP 200 `/api/health` and `X-Elpes-Slot: green`, and rolls back cleanly to `X-Elpes-Slot: blue` | 4 |

## Checkpoints

Single feature branch `tee-36/staging-blue-green-cicd` branched from `origin/main` with four ordered commits (explicitly approved by the requester on 10 December 2026 in batch mode because GitButler is not installed on this workstation; each slice remains separated by commit and can be split into stacked PRs if required at publish time):

1. **Containers & Nginx TLS 1.3** (`logic`): this spec, `gunicorn` dependency, `.dockerignore`, `api`/`web` multi-stage Dockerfiles, RGPD-safe Nginx TLS 1.3 & slot templates, `compose.infra.yml`, `compose.slot.yml`, `deploy/staging.env.example`.
2. **Blue/Green & rollback scripts + runbook** (`logic`): `validate-env.sh`, `deploy-blue-green.sh`, `rollback.sh`, `bootstrap-host.sh`, `docs/engineering/staging-deployment.md`.
3. **CI/CD pipelines** (`logic`): `.github/workflows/cd-staging.yml` and `.github/workflows/ops-verify.yml`.
4. **Automated ops tests & Docker demo** (`logic`): `scripts/deploy/blue-green.mjs`, `scripts/deploy/blue-green.test.mjs` (in `npm run gate`), and local Docker Blue → Green → Rollback verification.

## Out of scope and live-host handoff

- Provisioning the final VPS IP, DNS A/AAAA records, Let's Encrypt certificate issuance, and entering live clinic secrets into GitHub Environment `staging` wait on `OPS-01` (João's server options report) and the weekend client hosting decision (Luis & Gladys). Once approved, follow [docs/engineering/staging-deployment.md](../../docs/engineering/staging-deployment.md) to complete live-host cutover evidence on this Linear issue.
- Production cluster/backups automation (`RF-24` / `RNF-06`) and performance baselines (`QA-02`) remain separate issues.
