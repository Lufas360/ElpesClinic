#!/usr/bin/env bash
# Idempotent Linux VM bootstrap for the isolated Elpes Clinic staging host (TEE-36 / OPS-02).
# Usage: bootstrap-host.sh [BASE_DIR=/srv/elpes-staging] [DEPLOY_USER=<non-root deploy user>]
set -euo pipefail

BASE_DIR="${1:-/srv/elpes-staging}"
DEPLOY_USER="${2:-${ELPES_DEPLOY_USER:-${SUDO_USER:-$(id -un)}}}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

for tool in docker curl; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "ERROR: Required tool '$tool' is not installed." >&2
    exit 1
  fi
done

if ! docker compose version >/dev/null 2>&1; then
  echo "ERROR: Docker Compose v2 plugin ('docker compose') is required." >&2
  exit 1
fi

if ! docker compose up --help 2>&1 | grep -q -- '--wait-timeout'; then
  echo "ERROR: Docker Compose with 'up --wait-timeout' support (v2.17+) is required." >&2
  exit 1
fi

if ! id "$DEPLOY_USER" >/dev/null 2>&1; then
  echo "ERROR: Deploy user '$DEPLOY_USER' does not exist." >&2
  exit 1
fi

if [[ "$DEPLOY_USER" == "root" ]]; then
  echo "WARNING: Running with DEPLOY_USER=root. Pass a dedicated non-root deploy user (in the docker group) for SSH CI deploys." >&2
fi

mkdir -p "$BASE_DIR/deploy" "$BASE_DIR/state/upstreams" "$BASE_DIR/backups" "$BASE_DIR/certbot"
chmod 0750 "$BASE_DIR" "$BASE_DIR/deploy" "$BASE_DIR/state" "$BASE_DIR/state/upstreams" "$BASE_DIR/backups"
chmod 0755 "$BASE_DIR/certbot"

if [[ ! -f "$BASE_DIR/staging.env" ]]; then
  cp "$DEPLOY_DIR/staging.env.example" "$BASE_DIR/staging.env"
  chmod 0600 "$BASE_DIR/staging.env"
  echo "Created $BASE_DIR/staging.env (chmod 600). Populate secrets before the first deploy."
else
  chmod 0600 "$BASE_DIR/staging.env"
  echo "Kept existing $BASE_DIR/staging.env (verified chmod 600)."
fi

if [[ "$(id -u)" -eq 0 ]]; then
  DEPLOY_GROUP="$(id -gn "$DEPLOY_USER")"
  chown -R "${DEPLOY_USER}:${DEPLOY_GROUP}" "$BASE_DIR"
  chmod 0600 "$BASE_DIR/staging.env"
  echo "Set ownership of $BASE_DIR (including 0600 staging.env) to ${DEPLOY_USER}:${DEPLOY_GROUP}."
fi

cat <<EOF

Next steps on the approved staging VM:
1. Edit $BASE_DIR/staging.env (owned by ${DEPLOY_USER}, mode 0600) with fresh random keys:
   - SECRET_KEY:        openssl rand -base64 48
   - DB_PASSWORD:       openssl rand -base64 24
   - DB_ENCRYPTION_KEY: openssl rand -base64 32
   - DB_BLIND_INDEX_KEY: openssl rand -base64 32  (must differ from DB_ENCRYPTION_KEY)
2. Validate secrets before deploying (as ${DEPLOY_USER}):
   $BASE_DIR/deploy/scripts/validate-env.sh $BASE_DIR/staging.env
3. Issue TLS certificate for ELPES_SERVER_NAME via Certbot (Let's Encrypt) into /etc/letsencrypt
   using webroot $BASE_DIR/certbot (mounted at /var/www/certbot in compose.infra.yml).
4. Configure GitHub Actions Environment 'staging' secrets & STAGING_PUBLIC_URL variable (see docs/engineering/staging-deployment.md).
EOF
