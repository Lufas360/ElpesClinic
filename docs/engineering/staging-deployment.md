# Staging Deployment & Blue/Green CI/CD Runbook (TEE-36 / OPS-02)

Owner: Daniel Ribeiro · Co-owner / Codeowner: Luis Henriques (`@Lufas360`) · Spec: [TEE-36-staging-deployment.md](../../specs/features/TEE-36-staging-deployment.md)

## Architecture

Staging runs on an isolated Linux Docker host with **production parity** (`APP_ENV=production`, `DEBUG=false`, `INTEGRATIONS=live`) and zero-downtime **Blue/Green** slot cutover.

```mermaid
flowchart LR
  Internet["HTTPS :443 (TLS 1.3)"] --> Edge["Edge Nginx (proxy)"]
  Edge -->|active.conf: blue| WebBlue["web-blue (SPA + static)"]
  Edge -. standby .-> WebGreen["web-green (SPA + static)"]
  WebBlue -->|slot-internal| ApiBlue["api-blue (Gunicorn)"]
  WebGreen -->|slot-internal| ApiGreen["api-green (Gunicorn)"]
  ApiBlue --> DB[("PostgreSQL 17 (db)")]
  ApiGreen --> DB
  Worker["db_worker (active slot only)"] --> DB
```

- **Isolation:** Only `proxy` binds ports `80`/`443`. PostgreSQL (`db`), `api-*`, `web-*`, and `worker-*` stay on internal Docker networks. Each slot has its own `slot-internal` bridge so `web-blue` can never reach `api-green`.
- **Single active background worker:** `manage.py db_worker` runs under Compose profile `worker` so only the active slot consumes `django_tasks_db` jobs; cutover and rollback stop the previous worker gracefully (`stop_grace_period: 30s`) before starting the new one.
- **RGPD & TLS (`rgpd-tecnico.md` §1.1, §4.1):** Edge Nginx rejects unknown `Host` headers (`return 444` on port 80, `ssl_reject_handshake on` on port 443), redirects HTTP→canonical HTTPS `${ELPES_SERVER_NAME}` (allowing `/.well-known/acme-challenge/` from `/srv/elpes-staging/certbot`), enforces TLS 1.3 with GCM/Poly1305 ciphers and `Strict-Transport-Security: max-age=63072000; includeSubDomains; preload`, overwrites `X-Forwarded-For` with `$remote_addr` (`NUM_PROXIES=1`), and logs only `$request_method $uri` (omitting query strings so PII and OAuth/webhook tokens never enter logs). Gunicorn similarly logs `%(U)s` without query parameters. All containers use Docker `json-file` log rotation (`10m` × `5`).

## Host suitability checklist (`OPS-01` handoff)

Existing shared website hosting (e.g., WordPress/cPanel) is **not** automatically sufficient. An approved staging VM must provide:

1. Linux VM (Ubuntu 24.04 LTS or Debian 12) with Docker Engine + Docker Compose v2.17 or later and SSH key-only login (no password auth, dedicated non-root deploy user in `docker` group).
2. Dedicated DNS subdomain (e.g., `staging.<clinic-domain>`) pointing to the VM's public IP with ports `80` and `443` reachable for Let's Encrypt TLS and Meta/Google HTTPS callbacks.
3. Persistent volume storage for PostgreSQL 17 and off-host snapshot/backup support (`RNF-06`).
4. EU data residency (RGPD compliance).

## Secret management (`R-SECRETS`)

No secrets are committed to Git. Secrets live in two isolated locations:

1. **Staging VM (`/srv/elpes-staging/staging.env`, owned by the dedicated non-root deploy user, `chmod 600`):** created by `deploy/scripts/bootstrap-host.sh /srv/elpes-staging <deploy-user>` from [`deploy/staging.env.example`](../../deploy/staging.env.example). Holds `SECRET_KEY`, `DB_PASSWORD`, `DB_ENCRYPTION_KEY`, `DB_BLIND_INDEX_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `ELPES_SERVER_NAME`, and provider credentials (`GOOGLE_*`, `META_*`). `deploy/scripts/validate-env.sh` enforces `0600`/`0400` permissions, production parity, and refuses weak/placeholder/duplicate keys before any container starts.
2. **GitHub Actions Environment `staging`:**
   - **Secrets:**
     - `STAGING_HOST` — staging VM hostname or IP
     - `STAGING_PORT` — SSH port (optional, defaults to `22`)
     - `STAGING_SSH_USER` — dedicated non-root deploy user (owner of `/srv/elpes-staging`, member of `docker` group)
     - `STAGING_SSH_KEY` — dedicated ED25519 private key for CI
     - `STAGING_SSH_KNOWN_HOSTS` — pinned SSH host public key (`ssh-keyscan -t ed25519 <host>`); CI uses `StrictHostKeyChecking=yes` (never `no`)
     - `GHCR_READ_TOKEN` — optional read-only `read:packages` token if pulling images from another repo/account (by default, images carry `org.opencontainers.image.source` so the repo-scoped `GITHUB_TOKEN` can pull private GHCR packages directly)
   - **Variables:**
     - `STAGING_PUBLIC_URL` — public HTTPS URL (e.g., `https://staging.<domain>`), used by GitHub Environment `url` and post-deploy `/api/health` + `/` verification

## HTTPS callbacks

Once DNS and TLS are active on `ELPES_SERVER_NAME`:

- **Google Calendar OAuth:** `https://<ELPES_SERVER_NAME>/api/v1/google-calendar/oauth/callback`
- **Meta webhooks (WhatsApp / Instagram / Messenger / Leadgen):** `https://<ELPES_SERVER_NAME>/api/v1/webhooks/meta/<source>`
- **Health probe:** `https://<ELPES_SERVER_NAME>/api/health` → `200 {"status": "ok", "database": "ok"}`

## CI/CD workflow (`.github/workflows/cd-staging.yml`)

- **On push to `main`:**
  1. `gate` runs `npm run gate` (web + backend checks + pytest against Postgres 17).
  2. `build-and-push` builds `deploy/docker/api.Dockerfile` and `deploy/docker/web.Dockerfile`, runs container smoke checks, and pushes immutable SHA-tagged images (`ghcr.io/<owner>/elpes-clinic-api:<sha>` and `ghcr.io/<owner>/elpes-clinic-web:<sha>`).
  3. `deploy-staging` syncs `deploy/` to `/srv/elpes-staging/deploy`, runs `deploy-blue-green.sh`, and verifies `https://<staging>/api/health` externally.
- **Manual rollback (Actions UI):** Run `CD Staging (Blue/Green)` via `workflow_dispatch` with `action=rollback`.
- **Manual rollback (SSH):**
  ```sh
  /srv/elpes-staging/deploy/scripts/rollback.sh \
    --env-file /srv/elpes-staging/staging.env \
    --state-dir /srv/elpes-staging/state
  ```

## Safe schema migrations for Blue/Green

Because both `blue` and `green` share the staging PostgreSQL database during cutover and rollback, schema migrations must follow **expand-and-contract**: add nullable columns or new tables first, deploy code that handles both schemas, and remove obsolete columns only in a later release after rollback to the old image is no longer needed.

## Inspecting logs & active slot

```sh
cat /srv/elpes-staging/state/release.env
tail -n 20 /srv/elpes-staging/state/deploy.log
docker compose -f /srv/elpes-staging/deploy/compose.infra.yml -p elpes-staging-infra logs --tail=100 proxy db
docker compose -f /srv/elpes-staging/deploy/compose.slot.yml -p elpes-staging-blue logs --tail=100 api web worker
```
