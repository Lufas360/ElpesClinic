#!/usr/bin/env bash
# Instant Blue/Green rollback to the previous warm slot (TEE-36 / OPS-02).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

ENV_FILE="${ELPES_ENV_FILE:-/srv/elpes-staging/staging.env}"
STATE_DIR="${ELPES_STATE_DIR:-/srv/elpes-staging/state}"
EDGE_URL="${ELPES_EDGE_URL:-}"
LOCAL_HTTP="${ELPES_LOCAL_HTTP:-0}"
HEALTH_TIMEOUT="${ELPES_HEALTH_TIMEOUT:-30}"
EDGE_HEALTH_TIMEOUT="${ELPES_EDGE_HEALTH_TIMEOUT:-20}"
INFRA_PROJECT="${ELPES_INFRA_PROJECT:-elpes-staging-infra}"
SLOT_PREFIX="${ELPES_SLOT_PREFIX:-elpes-staging}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --state-dir) STATE_DIR="$2"; shift 2 ;;
    --edge-url) EDGE_URL="$2"; shift 2 ;;
    --local-http) LOCAL_HTTP=1; shift ;;
    --health-timeout) HEALTH_TIMEOUT="$2"; shift 2 ;;
    *) echo "ERROR: Unknown argument: $1" >&2; exit 2 ;;
  esac
done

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

RELEASE_FILE="$STATE_DIR/release.env"
if [[ ! -f "$RELEASE_FILE" ]]; then
  echo "ERROR: No release state found at $RELEASE_FILE; cannot roll back." >&2
  exit 1
fi

ACTIVE_SLOT="$(read_env_value ACTIVE_SLOT "$RELEASE_FILE")"
ACTIVE_API_IMAGE="$(read_env_value ACTIVE_API_IMAGE "$RELEASE_FILE")"
ACTIVE_WEB_IMAGE="$(read_env_value ACTIVE_WEB_IMAGE "$RELEASE_FILE")"
PREVIOUS_SLOT="$(read_env_value PREVIOUS_SLOT "$RELEASE_FILE")"
PREVIOUS_API_IMAGE="$(read_env_value PREVIOUS_API_IMAGE "$RELEASE_FILE")"
PREVIOUS_WEB_IMAGE="$(read_env_value PREVIOUS_WEB_IMAGE "$RELEASE_FILE")"

if [[ "$PREVIOUS_SLOT" != "blue" && "$PREVIOUS_SLOT" != "green" ]] \
  || [[ "$ACTIVE_SLOT" != "blue" && "$ACTIVE_SLOT" != "green" ]] \
  || [[ "$PREVIOUS_SLOT" == "$ACTIVE_SLOT" ]] \
  || [[ -z "$PREVIOUS_API_IMAGE" || -z "$PREVIOUS_WEB_IMAGE" ]]; then
  echo "ERROR: No valid previous release recorded in $RELEASE_FILE; cannot roll back." >&2
  exit 1
fi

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
    if health_out="$(slot_compose "$slot" "$PREVIOUS_API_IMAGE" "$PREVIOUS_WEB_IMAGE" exec -T -e "HEALTH_HOST=${SERVER_NAME}" web sh -c \
        'wget -q -S -O - --header="Host: ${HEALTH_HOST}" --header="X-Forwarded-Proto: https" http://127.0.0.1:8080/api/health 2>&1')" \
      && spa_out="$(slot_compose "$slot" "$PREVIOUS_API_IMAGE" "$PREVIOUS_WEB_IMAGE" exec -T -e "HEALTH_HOST=${SERVER_NAME}" web sh -c \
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

echo "▸ Rolling back staging from '$ACTIVE_SLOT' to '$PREVIOUS_SLOT'"
if ! slot_compose "$PREVIOUS_SLOT" "$PREVIOUS_API_IMAGE" "$PREVIOUS_WEB_IMAGE" up -d api web; then
  echo "ERROR: Previous slot '$PREVIOUS_SLOT' failed to start; aborting rollback." >&2
  exit 1
fi

if ! check_slot_health "$PREVIOUS_SLOT"; then
  echo "ERROR: Previous slot '$PREVIOUS_SLOT' is unhealthy; aborting rollback." >&2
  exit 1
fi

BACKUP_UPSTREAM="$STATE_DIR/upstreams/.active.conf.prev"
cp -f "$STATE_DIR/upstreams/active.conf" "$BACKUP_UPSTREAM" 2>/dev/null || true

write_upstream_atomic "$PREVIOUS_SLOT"
if ! infra_compose exec -T proxy nginx -t; then
  echo "ERROR: nginx -t failed during rollback; restoring upstream." >&2
  [[ -f "$BACKUP_UPSTREAM" ]] && mv -f "$BACKUP_UPSTREAM" "$STATE_DIR/upstreams/active.conf"
  exit 1
fi
infra_compose exec -T proxy nginx -s reload

if ! check_edge_health "$PREVIOUS_SLOT"; then
  echo "ERROR: Edge health verification failed after switching to '$PREVIOUS_SLOT'; restoring '$ACTIVE_SLOT'." >&2
  if [[ -f "$BACKUP_UPSTREAM" ]]; then
    mv -f "$BACKUP_UPSTREAM" "$STATE_DIR/upstreams/active.conf"
    infra_compose exec -T proxy nginx -t && infra_compose exec -T proxy nginx -s reload || true
  fi
  exit 1
fi
echo "▸ Handing off single active db_worker back to '$PREVIOUS_SLOT'"
WORKER_HANDOFF_FAILED=0
if ! slot_compose "$ACTIVE_SLOT" "$ACTIVE_API_IMAGE" "$ACTIVE_WEB_IMAGE" \
  --profile worker stop --timeout 30 worker; then
  WORKER_HANDOFF_FAILED=1
fi
if [[ "$WORKER_HANDOFF_FAILED" -eq 0 ]] \
  && ! slot_compose "$PREVIOUS_SLOT" "$PREVIOUS_API_IMAGE" "$PREVIOUS_WEB_IMAGE" \
    --profile worker up -d --wait --wait-timeout 60 --force-recreate worker; then
  WORKER_HANDOFF_FAILED=1
fi

if [[ "$WORKER_HANDOFF_FAILED" -eq 1 ]]; then
  echo "ERROR: Worker handoff to '$PREVIOUS_SLOT' failed; attempting to restore '$ACTIVE_SLOT'." >&2
  PREVIOUS_WORKER_STOPPED=1
  if ! slot_compose "$PREVIOUS_SLOT" "$PREVIOUS_API_IMAGE" "$PREVIOUS_WEB_IMAGE" \
    --profile worker stop --timeout 30 worker; then
    echo "ERROR: Could not confirm the rollback target worker stopped; refusing to start another worker." >&2
    PREVIOUS_WORKER_STOPPED=0
  fi

  write_upstream_atomic "$ACTIVE_SLOT"
  if ! infra_compose exec -T proxy nginx -t; then
    echo "ERROR: Could not validate the active upstream during worker recovery." >&2
  elif ! infra_compose exec -T proxy nginx -s reload; then
    echo "ERROR: Could not reload the active upstream during worker recovery." >&2
  elif ! check_edge_health "$ACTIVE_SLOT"; then
    echo "ERROR: Active slot failed edge verification during worker recovery." >&2
  elif [[ "$PREVIOUS_WORKER_STOPPED" -eq 1 ]] \
    && ! slot_compose "$ACTIVE_SLOT" "$ACTIVE_API_IMAGE" "$ACTIVE_WEB_IMAGE" \
      --profile worker up -d --wait --wait-timeout 60 worker; then
    echo "ERROR: Could not restore the active slot's worker." >&2
  fi
  exit 1
fi

rm -f "$BACKUP_UPSTREAM" 2>/dev/null || true

ROLLED_BACK_AT="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
TMP_RELEASE="$(mktemp "$STATE_DIR/.release.env.XXXXXX")"
cat > "$TMP_RELEASE" <<EOF
ACTIVE_SLOT=${PREVIOUS_SLOT}
ACTIVE_API_IMAGE=${PREVIOUS_API_IMAGE}
ACTIVE_WEB_IMAGE=${PREVIOUS_WEB_IMAGE}
PREVIOUS_SLOT=${ACTIVE_SLOT}
PREVIOUS_API_IMAGE=${ACTIVE_API_IMAGE}
PREVIOUS_WEB_IMAGE=${ACTIVE_WEB_IMAGE}
DEPLOYED_AT=${ROLLED_BACK_AT}
EOF
chmod 0644 "$TMP_RELEASE"
mv -f "$TMP_RELEASE" "$RELEASE_FILE"

printf '%s action=rollback slot=%s previous=%s api=%s web=%s\n' \
  "$ROLLED_BACK_AT" "$PREVIOUS_SLOT" "$ACTIVE_SLOT" "$PREVIOUS_API_IMAGE" "$PREVIOUS_WEB_IMAGE" >> "$STATE_DIR/deploy.log"

echo "✓ Rollback complete: staging is active on slot '$PREVIOUS_SLOT'."
