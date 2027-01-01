#!/usr/bin/env bash
# Zero-downtime Blue/Green deployment for Elpes Clinic staging (TEE-36 / OPS-02).
#
# Guarantees:
# - Serialized via exclusive lockfile (no overlapping deploys or rollbacks).
# - Validates environment/secrets fail-closed before touching containers or database.
# - Runs `manage.py migrate --noinput` with the target image before starting target slot.
# - Verifies inactive slot `/api/health` (status=ok, database=ok) and SPA `/` BEFORE switching traffic.
# - Atomic Nginx upstream switch validated with `nginx -t` before graceful `nginx -s reload`.
# - Automatic rollback if post-cutover edge verification fails.
# - Single active `db_worker`: stops previous worker gracefully, starts target worker.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

ENV_FILE="${ELPES_ENV_FILE:-/srv/elpes-staging/staging.env}"
STATE_DIR="${ELPES_STATE_DIR:-/srv/elpes-staging/state}"
API_IMAGE="${ELPES_API_IMAGE:-}"
WEB_IMAGE="${ELPES_WEB_IMAGE:-}"
EDGE_URL="${ELPES_EDGE_URL:-}"
SKIP_PULL="${ELPES_SKIP_PULL:-0}"
LOCAL_HTTP="${ELPES_LOCAL_HTTP:-0}"
HEALTH_TIMEOUT="${ELPES_HEALTH_TIMEOUT:-45}"
EDGE_HEALTH_TIMEOUT="${ELPES_EDGE_HEALTH_TIMEOUT:-20}"
INFRA_PROJECT="${ELPES_INFRA_PROJECT:-elpes-staging-infra}"
SLOT_PREFIX="${ELPES_SLOT_PREFIX:-elpes-staging}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --state-dir) STATE_DIR="$2"; shift 2 ;;
    --api-image) API_IMAGE="$2"; shift 2 ;;
    --web-image) WEB_IMAGE="$2"; shift 2 ;;
    --edge-url) EDGE_URL="$2"; shift 2 ;;
    --skip-pull) SKIP_PULL=1; shift ;;
    --local-http) LOCAL_HTTP=1; shift ;;
    --health-timeout) HEALTH_TIMEOUT="$2"; shift 2 ;;
    *) echo "ERROR: Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$API_IMAGE" || -z "$WEB_IMAGE" ]]; then
  echo "ERROR: Both --api-image and --web-image are required." >&2
  exit 2
fi

mkdir -p "$STATE_DIR/upstreams"
LOCK_DIR="$STATE_DIR/.deploy.lock"
if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  echo "ERROR: Another deployment or rollback holds lock $LOCK_DIR." >&2
  exit 1
fi
cleanup_lock() {
  rmdir "$LOCK_DIR" 2>/dev/null || true
}
trap cleanup_lock EXIT
trap 'cleanup_lock; exit 130' INT
trap 'cleanup_lock; exit 143' TERM
trap 'cleanup_lock; exit 129' HUP

if [[ "$LOCAL_HTTP" == "1" ]]; then
  export ELPES_ALLOW_LOCAL_HTTP=1
  export ELPES_EDGE_TEMPLATE="$DEPLOY_DIR/nginx/edge-http-local.conf.template"
else
  export ELPES_EDGE_TEMPLATE="$DEPLOY_DIR/nginx/edge.conf.template"
fi

"$SCRIPT_DIR/validate-env.sh" "$ENV_FILE"

read_env_value() {
  local key="$1"
  local file="$2"
  local val=""
  while IFS= read -r raw_line || [[ -n "$raw_line" ]]; do
    local line="${raw_line%$'\r'}"
    if [[ "$line" =~ ^[[:space:]]*${key}=(.*)$ ]]; then
      val="${BASH_REMATCH[1]}"
      val="${val#\"}"
      val="${val%\"}"
      val="${val#\'}"
      val="${val%\'}"
    fi
  done < "$file"
  printf '%s' "$val"
}

SERVER_NAME="$(read_env_value ELPES_SERVER_NAME "$ENV_FILE")"
if [[ -z "$EDGE_URL" ]]; then
  if [[ "$LOCAL_HTTP" == "1" ]]; then
    EDGE_URL="http://127.0.0.1:${ELPES_HTTP_PORT:-8088}"
  else
    EDGE_URL="https://${SERVER_NAME}"
  fi
fi

export ELPES_ENV_FILE="$ENV_FILE"
export ELPES_UPSTREAM_DIR="$STATE_DIR/upstreams"
export ELPES_INFRA_PROJECT="$INFRA_PROJECT"

RELEASE_FILE="$STATE_DIR/release.env"
ACTIVE_SLOT=""
ACTIVE_API_IMAGE=""
ACTIVE_WEB_IMAGE=""
if [[ -f "$RELEASE_FILE" ]]; then
  ACTIVE_SLOT="$(read_env_value ACTIVE_SLOT "$RELEASE_FILE")"
  ACTIVE_API_IMAGE="$(read_env_value ACTIVE_API_IMAGE "$RELEASE_FILE")"
  ACTIVE_WEB_IMAGE="$(read_env_value ACTIVE_WEB_IMAGE "$RELEASE_FILE")"
fi

if [[ "$ACTIVE_SLOT" == "blue" ]]; then
  TARGET_SLOT="green"
  PREVIOUS_SLOT="blue"
elif [[ "$ACTIVE_SLOT" == "green" ]]; then
  TARGET_SLOT="blue"
  PREVIOUS_SLOT="green"
else
  TARGET_SLOT="blue"
  PREVIOUS_SLOT=""
fi

echo "▸ Deploying target slot '$TARGET_SLOT' (previous: '${PREVIOUS_SLOT:-none}')"

if [[ "$SKIP_PULL" != "1" ]]; then
  docker pull "$API_IMAGE"
  docker pull "$WEB_IMAGE"
fi

infra_compose() {
  local files=(-f "$DEPLOY_DIR/compose.infra.yml")
  if [[ "$LOCAL_HTTP" == "1" ]]; then
    files+=(-f "$DEPLOY_DIR/compose.infra.local-http.yml")
  fi
  docker compose "${files[@]}" --env-file "$ENV_FILE" -p "$INFRA_PROJECT" "$@"
}

slot_compose() {
  local slot="$1"
  local api_img="$2"
  local web_img="$3"
  shift 3
  ELPES_SLOT="$slot" \
  ELPES_SLOT_PROJECT="${SLOT_PREFIX}-${slot}" \
  ELPES_API_IMAGE="$api_img" \
  ELPES_WEB_IMAGE="$web_img" \
  docker compose -f "$DEPLOY_DIR/compose.slot.yml" --env-file "$ENV_FILE" -p "${SLOT_PREFIX}-${slot}" "$@"
}

write_upstream_atomic() {
  local slot="$1"
  if [[ "$slot" != "blue" && "$slot" != "green" ]]; then
    echo "ERROR: Invalid slot name '$slot'." >&2
    exit 1
  fi
  local tmp_file
  tmp_file="$(mktemp "$STATE_DIR/upstreams/.active.conf.XXXXXX")"
  sed "s/__SLOT__/${slot}/g" "$DEPLOY_DIR/nginx/upstream.conf.template" > "$tmp_file"
  chmod 0644 "$tmp_file"
  mv -f "$tmp_file" "$STATE_DIR/upstreams/active.conf"
}

check_slot_health() {
  local slot="$1"
  local deadline=$((SECONDS + HEALTH_TIMEOUT))
  while (( SECONDS < deadline )); do
    local health_out=""
    local spa_out=""
    if health_out="$(slot_compose "$slot" "$API_IMAGE" "$WEB_IMAGE" exec -T -e "HEALTH_HOST=${SERVER_NAME}" web sh -c \
        'wget -q -S -O - --header="Host: ${HEALTH_HOST}" --header="X-Forwarded-Proto: https" http://127.0.0.1:8080/api/health 2>&1')" \
      && spa_out="$(slot_compose "$slot" "$API_IMAGE" "$WEB_IMAGE" exec -T -e "HEALTH_HOST=${SERVER_NAME}" web sh -c \
        'wget -q -S -O /dev/null --header="Host: ${HEALTH_HOST}" --header="X-Forwarded-Proto: https" http://127.0.0.1:8080/ 2>&1')"; then
      if printf '%s\n' "$health_out" | grep -Eq 'HTTP/1\.[01] 200([[:space:]]|$)' \
        && printf '%s\n' "$health_out" | grep -Eq '"status":[[:space:]]*"ok"' \
        && printf '%s\n' "$health_out" | grep -Eq '"database":[[:space:]]*"ok"' \
        && printf '%s\n' "$spa_out" | grep -Eq 'HTTP/1\.[01] 200([[:space:]]|$)' \
        && printf '%s\n' "$spa_out" | grep -qi "X-Elpes-Slot: ${slot}"; then
        return 0
      fi
    fi
    sleep 2
  done
  return 1
}

check_edge_health() {
  local expected_slot="$1"
  local deadline=$((SECONDS + EDGE_HEALTH_TIMEOUT))
  while (( SECONDS < deadline )); do
    local headers_file body_file spa_headers_file status_code spa_status_code
    headers_file="$(mktemp)"
    body_file="$(mktemp)"
    spa_headers_file="$(mktemp)"
    status_code="$(curl -sS -m 5 -D "$headers_file" -o "$body_file" -w '%{http_code}' \
      -H "Host: ${SERVER_NAME}" "${EDGE_URL}/api/health" 2>/dev/null || echo "000")"
    spa_status_code="$(curl -sS -m 5 -D "$spa_headers_file" -o /dev/null -w '%{http_code}' \
      -H "Host: ${SERVER_NAME}" "${EDGE_URL}/" 2>/dev/null || echo "000")"
    if [[ "$status_code" == "200" ]] \
      && [[ "$spa_status_code" == "200" ]] \
      && grep -Eq '"status":[[:space:]]*"ok"' "$body_file" \
      && grep -Eq '"database":[[:space:]]*"ok"' "$body_file" \
      && grep -qi "X-Elpes-Slot: ${expected_slot}" "$headers_file" \
      && grep -qi "X-Elpes-Slot: ${expected_slot}" "$spa_headers_file"; then
      rm -f "$headers_file" "$body_file" "$spa_headers_file"
      return 0
    fi
    rm -f "$headers_file" "$body_file" "$spa_headers_file"
    sleep 1
  done
  return 1
}

echo "▸ Ensuring shared Postgres 17 is healthy"
infra_compose up -d db --wait

echo "▸ Running Django migrations with new image before slot cutover"
slot_compose "$TARGET_SLOT" "$API_IMAGE" "$WEB_IMAGE" run --rm --no-deps api python manage.py migrate --noinput

echo "▸ Starting inactive slot '$TARGET_SLOT' (api + web)"
if ! slot_compose "$TARGET_SLOT" "$API_IMAGE" "$WEB_IMAGE" up -d --force-recreate --remove-orphans api web; then
  echo "ERROR: Target slot '$TARGET_SLOT' failed to start healthy containers. Stopping failed slot without cutover." >&2
  slot_compose "$TARGET_SLOT" "$API_IMAGE" "$WEB_IMAGE" stop api web >/dev/null 2>&1 || true
  exit 1
fi

echo "▸ Verifying '$TARGET_SLOT' readiness before traffic switch"
if ! check_slot_health "$TARGET_SLOT"; then
  echo "ERROR: Target slot '$TARGET_SLOT' failed readiness checks. Aborting without cutover." >&2
  slot_compose "$TARGET_SLOT" "$API_IMAGE" "$WEB_IMAGE" stop api web >/dev/null 2>&1 || true
  exit 1
fi

PROXY_RUNNING=0
if [[ -n "$(infra_compose ps -q --status running proxy 2>/dev/null || true)" ]]; then
  PROXY_RUNNING=1
fi

BACKUP_UPSTREAM=""
if [[ -f "$STATE_DIR/upstreams/active.conf" ]]; then
  BACKUP_UPSTREAM="$STATE_DIR/upstreams/.active.conf.prev"
  cp -f "$STATE_DIR/upstreams/active.conf" "$BACKUP_UPSTREAM"
fi

echo "▸ Switching edge Nginx upstream atomically to '$TARGET_SLOT'"
write_upstream_atomic "$TARGET_SLOT"

if [[ "$PROXY_RUNNING" -eq 1 ]]; then
  if ! infra_compose exec -T proxy nginx -t; then
    echo "ERROR: nginx -t failed after upstream update. Restoring previous upstream." >&2
    if [[ -n "$BACKUP_UPSTREAM" && -f "$BACKUP_UPSTREAM" ]]; then
      mv -f "$BACKUP_UPSTREAM" "$STATE_DIR/upstreams/active.conf"
    fi
    slot_compose "$TARGET_SLOT" "$API_IMAGE" "$WEB_IMAGE" stop api web >/dev/null 2>&1 || true
    exit 1
  fi
  infra_compose exec -T proxy nginx -s reload
else
  infra_compose up -d proxy --wait
fi

echo "▸ Verifying live edge endpoint (${EDGE_URL}/api/health -> slot=${TARGET_SLOT})"
if ! check_edge_health "$TARGET_SLOT"; then
  echo "ERROR: Edge verification failed after cutover to '$TARGET_SLOT'." >&2
  if [[ -n "$PREVIOUS_SLOT" ]]; then
    echo "▸ Automatically rolling back edge upstream to '$PREVIOUS_SLOT'" >&2
    write_upstream_atomic "$PREVIOUS_SLOT"
    if infra_compose exec -T proxy nginx -t; then
      infra_compose exec -T proxy nginx -s reload || true
    fi
  fi
  rm -f "$BACKUP_UPSTREAM" 2>/dev/null || true
  slot_compose "$TARGET_SLOT" "$API_IMAGE" "$WEB_IMAGE" stop api web >/dev/null 2>&1 || true
  exit 1
fi

echo "▸ Handing off single active db_worker to '$TARGET_SLOT'"
WORKER_HANDOFF_FAILED=0
if [[ -n "$PREVIOUS_SLOT" ]]; then
  slot_compose "$PREVIOUS_SLOT" "${ACTIVE_API_IMAGE:-$API_IMAGE}" "${ACTIVE_WEB_IMAGE:-$WEB_IMAGE}" \
    --profile worker stop --timeout 30 worker || WORKER_HANDOFF_FAILED=1
fi
if [[ "$WORKER_HANDOFF_FAILED" -eq 0 ]] \
  && ! slot_compose "$TARGET_SLOT" "$API_IMAGE" "$WEB_IMAGE" \
    --profile worker up -d --wait --wait-timeout 60 --force-recreate worker; then
  WORKER_HANDOFF_FAILED=1
fi

if [[ "$WORKER_HANDOFF_FAILED" -eq 1 ]]; then
  echo "ERROR: Worker handoff to '$TARGET_SLOT' failed; attempting to restore the previous slot." >&2
  TARGET_WORKER_STOPPED=1
  if ! slot_compose "$TARGET_SLOT" "$API_IMAGE" "$WEB_IMAGE" \
    --profile worker stop --timeout 30 worker; then
    echo "ERROR: Could not confirm the target worker stopped; refusing to start another worker." >&2
    TARGET_WORKER_STOPPED=0
  fi

  if [[ -n "$PREVIOUS_SLOT" ]]; then
    write_upstream_atomic "$PREVIOUS_SLOT"
    if ! infra_compose exec -T proxy nginx -t; then
      echo "ERROR: Could not validate the previous upstream during worker recovery." >&2
    elif ! infra_compose exec -T proxy nginx -s reload; then
      echo "ERROR: Could not reload the previous upstream during worker recovery." >&2
    elif ! check_edge_health "$PREVIOUS_SLOT"; then
      echo "ERROR: Previous slot failed edge verification during worker recovery." >&2
    elif [[ "$TARGET_WORKER_STOPPED" -eq 1 ]] \
      && ! slot_compose "$PREVIOUS_SLOT" "${ACTIVE_API_IMAGE:-$API_IMAGE}" "${ACTIVE_WEB_IMAGE:-$WEB_IMAGE}" \
        --profile worker up -d --wait --wait-timeout 60 worker; then
      echo "ERROR: Could not restore the previous slot's worker." >&2
    fi
  else
    echo "ERROR: No previous slot exists; the target web/API remain active without a verified worker." >&2
  fi
  exit 1
fi

rm -f "$BACKUP_UPSTREAM" 2>/dev/null || true

DEPLOYED_AT="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
TMP_RELEASE="$(mktemp "$STATE_DIR/.release.env.XXXXXX")"
cat > "$TMP_RELEASE" <<EOF
ACTIVE_SLOT=${TARGET_SLOT}
ACTIVE_API_IMAGE=${API_IMAGE}
ACTIVE_WEB_IMAGE=${WEB_IMAGE}
PREVIOUS_SLOT=${PREVIOUS_SLOT}
PREVIOUS_API_IMAGE=${ACTIVE_API_IMAGE}
PREVIOUS_WEB_IMAGE=${ACTIVE_WEB_IMAGE}
DEPLOYED_AT=${DEPLOYED_AT}
EOF
chmod 0644 "$TMP_RELEASE"
mv -f "$TMP_RELEASE" "$RELEASE_FILE"

printf '%s action=deploy slot=%s previous=%s api=%s web=%s\n' \
  "$DEPLOYED_AT" "$TARGET_SLOT" "${PREVIOUS_SLOT:-none}" "$API_IMAGE" "$WEB_IMAGE" >> "$STATE_DIR/deploy.log"

echo "✓ Staging deployment active on slot '$TARGET_SLOT' (warm standby: '${PREVIOUS_SLOT:-none}')."
