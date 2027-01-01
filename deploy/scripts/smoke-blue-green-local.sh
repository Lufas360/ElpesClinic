#!/usr/bin/env bash
# End-to-end Blue -> Green -> Rollback smoke verification using real Docker containers + Postgres 17.
# Uses isolated project/network/volume names and throwaway keys so local dev databases are never touched.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_ROOT="$(cd "$DEPLOY_DIR/.." && pwd)"

RUN_ID="elpes-smoke-$$"
WORK_DIR="$(mktemp -d)"
HTTP_PORT="${ELPES_SMOKE_PORT:-18088}"
API_IMAGE="elpes-clinic-api:smoke-${RUN_ID}"
WEB_IMAGE="elpes-clinic-web:smoke-${RUN_ID}"

export ELPES_INFRA_PROJECT="${RUN_ID}-infra"
export ELPES_SLOT_PREFIX="${RUN_ID}"
export ELPES_NETWORK="${RUN_ID}-net"
export ELPES_PG_VOLUME="${RUN_ID}-pgdata"
export ELPES_HTTP_PORT="${HTTP_PORT}"

cleanup() {
  echo "▸ Cleaning up smoke test containers, network, volume and images ($RUN_ID)"
  for slot in blue green; do
    ELPES_SLOT="$slot" \
    ELPES_SLOT_PROJECT="${ELPES_SLOT_PREFIX}-${slot}" \
    ELPES_API_IMAGE="$API_IMAGE" \
    ELPES_WEB_IMAGE="$WEB_IMAGE" \
    ELPES_ENV_FILE="$WORK_DIR/staging.env" \
    docker compose -f "$DEPLOY_DIR/compose.slot.yml" --env-file "$WORK_DIR/staging.env" \
      -p "${ELPES_SLOT_PREFIX}-${slot}" --profile worker down -v --remove-orphans >/dev/null 2>&1 || true
  done
  ELPES_ENV_FILE="$WORK_DIR/staging.env" \
  ELPES_UPSTREAM_DIR="$WORK_DIR/state/upstreams" \
  docker compose -f "$DEPLOY_DIR/compose.infra.yml" -f "$DEPLOY_DIR/compose.infra.local-http.yml" \
    --env-file "$WORK_DIR/staging.env" -p "$ELPES_INFRA_PROJECT" down -v --remove-orphans >/dev/null 2>&1 || true
  docker image rm -f "$API_IMAGE" "$WEB_IMAGE" >/dev/null 2>&1 || true
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

# Generate throwaway cryptographic test keys (never real secrets).
python_bin="$(command -v python3 || command -v python)"
"$python_bin" - "$WORK_DIR/staging.env" "$HTTP_PORT" <<'PY'
import base64, os, secrets, sys
path, port = sys.argv[1], sys.argv[2]
content = f"""APP_ENV=production
DEBUG=false
SECRET_KEY={secrets.token_urlsafe(48)}
ALLOWED_HOSTS=staging.local.invalid,127.0.0.1
CSRF_TRUSTED_ORIGINS=http://staging.local.invalid:{port},http://127.0.0.1:{port}
NUM_PROXIES=1
DB_NAME=elpes_smoke
DB_USER=elpes_smoke
DB_PASSWORD={secrets.token_urlsafe(24)}
DB_HOST=db
DB_PORT=5432
DB_ENCRYPTION_KEY={base64.b64encode(os.urandom(32)).decode()}
DB_BLIND_INDEX_KEY={base64.b64encode(os.urandom(32)).decode()}
INTEGRATIONS=live
DEV_AUTO_LOGIN_USER=
LOG_LEVEL=INFO
ELPES_SERVER_NAME=staging.local.invalid
"""
with open(path, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(content)
PY
chmod 600 "$WORK_DIR/staging.env"

echo "▸ Building production API and Web images"
docker build -f "$DEPLOY_DIR/docker/api.Dockerfile" -t "$API_IMAGE" "$REPO_ROOT"
docker build -f "$DEPLOY_DIR/docker/web.Dockerfile" -t "$WEB_IMAGE" "$REPO_ROOT"

host_path() {
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -m "$1"
  else
    printf '%s' "$1"
  fi
}

echo "▸ Validating production TLS 1.3 edge.conf.template with nginx -t"
TLS_TEST_DIR="$WORK_DIR/tls-test"
mkdir -p "$TLS_TEST_DIR/letsencrypt/live/staging.local.invalid" "$TLS_TEST_DIR/upstreams" "$TLS_TEST_DIR/certbot"
sed 's/__SLOT__/blue/g' "$DEPLOY_DIR/nginx/upstream.conf.template" > "$TLS_TEST_DIR/upstreams/active.conf"
if command -v openssl >/dev/null 2>&1; then
  MSYS_NO_PATHCONV=1 openssl req -x509 -newkey rsa:2048 -nodes -days 1 \
    -subj "/CN=staging.local.invalid" \
    -keyout "$(host_path "$TLS_TEST_DIR/letsencrypt/live/staging.local.invalid/privkey.pem")" \
    -out "$(host_path "$TLS_TEST_DIR/letsencrypt/live/staging.local.invalid/fullchain.pem")" 2>/dev/null
else
  MSYS_NO_PATHCONV=1 docker run --rm --user 0 --entrypoint python -v "$(host_path "$TLS_TEST_DIR/letsencrypt/live/staging.local.invalid"):/out" "$API_IMAGE" -c '
import datetime
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "staging.local.invalid")])
now = datetime.datetime.now(datetime.timezone.utc)
cert = (
    x509.CertificateBuilder()
    .subject_name(subject).issuer_name(issuer).public_key(key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now).not_valid_after(now + datetime.timedelta(days=1))
    .sign(key, hashes.SHA256())
)
open("/out/privkey.pem", "wb").write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
open("/out/fullchain.pem", "wb").write(cert.public_bytes(serialization.Encoding.PEM))
'
fi
MSYS_NO_PATHCONV=1 docker run --rm \
  -e NGINX_ENVSUBST_FILTER="^ELPES_" \
  -e ELPES_SERVER_NAME="staging.local.invalid" \
  -v "$(host_path "$DEPLOY_DIR/nginx/edge.conf.template"):/etc/nginx/templates/default.conf.template:ro" \
  -v "$(host_path "$TLS_TEST_DIR/upstreams"):/etc/nginx/upstreams:ro" \
  -v "$(host_path "$TLS_TEST_DIR/letsencrypt"):/etc/letsencrypt:ro" \
  -v "$(host_path "$TLS_TEST_DIR/certbot"):/var/www/certbot:ro" \
  nginx:1.27-alpine sh -c '/docker-entrypoint.d/20-envsubst-on-templates.sh && nginx -t'
echo "✓ Production TLS 1.3 edge.conf.template passed nginx -t"

assert_edge_slot() {
  local expected="$1"
  local headers body spa_headers code spa_code
  headers="$(mktemp)"
  body="$(mktemp)"
  spa_headers="$(mktemp)"
  code="$(curl -sS -D "$headers" -o "$body" -w '%{http_code}' -H "Host: staging.local.invalid" "http://127.0.0.1:${HTTP_PORT}/api/health")"
  spa_code="$(curl -sS -D "$spa_headers" -o /dev/null -w '%{http_code}' -H "Host: staging.local.invalid" "http://127.0.0.1:${HTTP_PORT}/")"
  if [[ "$code" != "200" ]] || [[ "$spa_code" != "200" ]] \
    || ! grep -Eq '"status":[[:space:]]*"ok"' "$body" \
    || ! grep -qi "X-Elpes-Slot: ${expected}" "$headers" \
    || ! grep -qi "X-Elpes-Slot: ${expected}" "$spa_headers"; then
    echo "ERROR: Expected slot '${expected}' with HTTP 200 on /api/health and /, got ${code} and ${spa_code}" >&2
    cat "$headers" "$body" "$spa_headers" >&2
    rm -f "$headers" "$body" "$spa_headers"
    exit 1
  fi
  rm -f "$headers" "$body" "$spa_headers"
  echo "✓ Edge /api/health and SPA / verified on slot '${expected}'"
}

assert_single_worker() {
  local expected_slot="$1"
  local other_slot="green"
  [[ "$expected_slot" == "green" ]] && other_slot="blue"
  local active_count other_count
  active_count="$(docker ps --filter "label=com.docker.compose.project=${ELPES_SLOT_PREFIX}-${expected_slot}" --filter "label=com.docker.compose.service=worker" --filter "status=running" -q | wc -l | tr -d '[:space:]')"
  other_count="$(docker ps --filter "label=com.docker.compose.project=${ELPES_SLOT_PREFIX}-${other_slot}" --filter "label=com.docker.compose.service=worker" --filter "status=running" -q | wc -l | tr -d '[:space:]')"
  if [[ "$active_count" != "1" || "$other_count" != "0" ]]; then
    echo "ERROR: Expected 1 worker on '${expected_slot}' and 0 on '${other_slot}', got ${active_count}/${other_count}" >&2
    exit 1
  fi
  echo "✓ Single active db_worker verified on slot '${expected_slot}'"
}

echo "▸ Step 1: Initial deploy -> blue"
"$SCRIPT_DIR/deploy-blue-green.sh" \
  --env-file "$WORK_DIR/staging.env" \
  --state-dir "$WORK_DIR/state" \
  --api-image "$API_IMAGE" \
  --web-image "$WEB_IMAGE" \
  --edge-url "http://127.0.0.1:${HTTP_PORT}" \
  --skip-pull \
  --local-http
assert_edge_slot "blue"
assert_single_worker "blue"

echo "▸ Step 2: Zero-downtime cutover -> green"
"$SCRIPT_DIR/deploy-blue-green.sh" \
  --env-file "$WORK_DIR/staging.env" \
  --state-dir "$WORK_DIR/state" \
  --api-image "$API_IMAGE" \
  --web-image "$WEB_IMAGE" \
  --edge-url "http://127.0.0.1:${HTTP_PORT}" \
  --skip-pull \
  --local-http
assert_edge_slot "green"
assert_single_worker "green"

echo "▸ Step 3: Instant rollback -> blue"
"$SCRIPT_DIR/rollback.sh" \
  --env-file "$WORK_DIR/staging.env" \
  --state-dir "$WORK_DIR/state" \
  --edge-url "http://127.0.0.1:${HTTP_PORT}" \
  --local-http
assert_edge_slot "blue"
assert_single_worker "blue"

echo "✓ Full Blue -> Green -> Rollback Docker smoke verification passed."
