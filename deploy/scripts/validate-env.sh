#!/usr/bin/env bash
# Validate staging/production environment secrets and hardening rules before starting any container.
# Never prints secret values (R-SECRETS, R-PII). Parses KEY=VALUE safely without executing the file.
# Written for Bash 3.2+ compatibility (Linux and macOS).
set -euo pipefail

ENV_FILE="${1:-/srv/elpes-staging/staging.env}"
ALLOW_LOCAL_HTTP="${ELPES_ALLOW_LOCAL_HTTP:-0}"

if [[ ! -f "$ENV_FILE" || ! -r "$ENV_FILE" ]]; then
  echo "ERROR: Environment file not found or unreadable: $ENV_FILE" >&2
  exit 1
fi

# Enforce owner-only file permissions (0600 or 0400) fail-closed on POSIX hosts.
uname_s="$(uname -s 2>/dev/null || echo unknown)"
if [[ "$ALLOW_LOCAL_HTTP" == "1" && ( "$uname_s" == MINGW* || "$uname_s" == MSYS* || "$uname_s" == CYGWIN* ) ]]; then
  : # Windows NTFS does not persist POSIX mode bits under Git Bash during local-http smoke tests.
else
  file_mode="$(stat -L -c '%a' "$ENV_FILE" 2>/dev/null || stat -L -f '%Lp' "$ENV_FILE" 2>/dev/null || true)"
  if [[ -z "$file_mode" || ! "$file_mode" =~ ^[0-7]{3,4}$ ]]; then
    echo "ERROR: Unable to verify file permissions on $ENV_FILE" >&2
    exit 1
  fi
  if [[ "$file_mode" != "600" && "$file_mode" != "0600" && "$file_mode" != "400" && "$file_mode" != "0400" ]]; then
    echo "ERROR: Environment file $ENV_FILE must have mode 0600 or 0400 (no group/world access); found ${file_mode}." >&2
    exit 1
  fi
fi

VAR_KEYS=()
VAR_VALS=()

set_var() {
  local k="$1"
  local v="$2"
  local i=0
  local count="${#VAR_KEYS[@]}"
  while (( i < count )); do
    if [[ "${VAR_KEYS[$i]}" == "$k" ]]; then
      VAR_VALS[$i]="$v"
      return
    fi
    i=$((i + 1))
  done
  VAR_KEYS+=("$k")
  VAR_VALS+=("$v")
}

get_var() {
  local k="$1"
  local i=0
  local count="${#VAR_KEYS[@]}"
  while (( i < count )); do
    if [[ "${VAR_KEYS[$i]}" == "$k" ]]; then
      printf '%s' "${VAR_VALS[$i]}"
      return
    fi
    i=$((i + 1))
  done
}

line_no=0
while IFS= read -r raw_line || [[ -n "$raw_line" ]]; do
  line_no=$((line_no + 1))
  line="${raw_line%$'\r'}"
  [[ -z "${line//[[:space:]]/}" ]] && continue
  [[ "$line" =~ ^[[:space:]]*# ]] && continue
  if [[ ! "$line" =~ ^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
    echo "ERROR: Malformed assignment on line $line_no of $ENV_FILE" >&2
    exit 1
  fi
  key="${BASH_REMATCH[1]}"
  val="${BASH_REMATCH[2]}"
  # Strip one pair of matching single or double quotes if present.
  if [[ "$val" =~ ^\"(.*)\"$ ]]; then
    val="${BASH_REMATCH[1]}"
  elif [[ "$val" =~ ^\'(.*)\'$ ]]; then
    val="${BASH_REMATCH[1]}"
  fi
  set_var "$key" "$val"
done < "$ENV_FILE"

errors=0
fail() {
  echo "ERROR: $1" >&2
  errors=$((errors + 1))
}

is_placeholder() {
  local lower
  lower="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  [[ -z "$lower" || "$lower" == *"changeme"* || "$lower" == *"change-me"* || "$lower" == *"placeholder"* || "$lower" == *"replace-me"* ]]
}

check_b64_32() {
  local name="$1"
  local value
  value="$(get_var "$name")"
  if [[ -z "$value" ]]; then
    fail "$name must be set."
    return
  fi
  local byte_len=""
  if command -v python3 >/dev/null 2>&1; then
    byte_len="$(ELPES_CHECK_VAL="$value" python3 -c 'import base64, os, sys
try:
    raw = base64.b64decode(os.environ["ELPES_CHECK_VAL"], validate=True)
except Exception:
    sys.exit(1)
print(len(raw))' 2>/dev/null || true)"
  else
    if printf '%s' "$value" | base64 -d >/dev/null 2>&1; then
      byte_len="$(printf '%s' "$value" | base64 -d 2>/dev/null | wc -c | tr -d '[:space:]')"
    fi
  fi
  if [[ "$byte_len" != "32" ]]; then
    fail "$name must be valid base64 decoding to exactly 32 bytes."
  fi
}

[[ "$(get_var APP_ENV)" == "production" ]] || fail "APP_ENV must be 'production' for staging/production parity."
[[ "$(get_var DEBUG)" == "false" ]] || fail "DEBUG must be 'false' outside development."
[[ "$(get_var INTEGRATIONS)" == "live" ]] || fail "INTEGRATIONS must be 'live' when APP_ENV=production."
[[ -z "$(get_var DEV_AUTO_LOGIN_USER)" ]] || fail "DEV_AUTO_LOGIN_USER must be empty outside development."

secret_key="$(get_var SECRET_KEY)"
if is_placeholder "$secret_key" || (( ${#secret_key} < 32 )); then
  fail "SECRET_KEY must be set to a random value of at least 32 characters."
fi

for required in DB_NAME DB_USER ELPES_SERVER_NAME ALLOWED_HOSTS CSRF_TRUSTED_ORIGINS; do
  [[ -n "$(get_var "$required")" ]] || fail "$required must be set."
done

db_password="$(get_var DB_PASSWORD)"
if is_placeholder "$db_password" || (( ${#db_password} < 16 )); then
  fail "DB_PASSWORD must be set to a non-placeholder value of at least 16 characters."
fi

enc_key="$(get_var DB_ENCRYPTION_KEY)"
blind_key="$(get_var DB_BLIND_INDEX_KEY)"
check_b64_32 "DB_ENCRYPTION_KEY"
check_b64_32 "DB_BLIND_INDEX_KEY"
if [[ -n "$enc_key" && "$enc_key" == "$blind_key" ]]; then
  fail "DB_ENCRYPTION_KEY and DB_BLIND_INDEX_KEY must differ."
fi

num_proxies="$(get_var NUM_PROXIES)"
num_proxies="${num_proxies:-0}"
if [[ ! "$num_proxies" =~ ^[0-9]+$ ]] || (( num_proxies < 1 )); then
  fail "NUM_PROXIES must be an integer >= 1 behind the edge Nginx reverse proxy."
fi

allowed_hosts="$(get_var ALLOWED_HOSTS)"
server_name="$(get_var ELPES_SERVER_NAME)"
if [[ -n "$server_name" && ! "$server_name" =~ ^[A-Za-z0-9.-]+$ ]]; then
  fail "ELPES_SERVER_NAME must contain only hostname characters (A-Z, a-z, 0-9, ., -)."
fi
if [[ -n "$allowed_hosts" ]]; then
  server_matched=0
  IFS=',' read -r -a host_list <<< "$allowed_hosts"
  for raw_host in "${host_list[@]}"; do
    host="${raw_host//[[:space:]]/}"
    if [[ -z "$host" || "$host" == "*" ]]; then
      fail "ALLOWED_HOSTS must not contain empty or wildcard (*) entries."
    fi
    if [[ "$host" == "$server_name" ]]; then
      server_matched=1
    fi
  done
  if [[ -n "$server_name" && "$server_matched" -ne 1 ]]; then
    fail "ELPES_SERVER_NAME must be included in ALLOWED_HOSTS."
  fi
fi

csrf_origins="$(get_var CSRF_TRUSTED_ORIGINS)"
if [[ -n "$csrf_origins" ]]; then
  IFS=',' read -r -a origin_list <<< "$csrf_origins"
  for raw_origin in "${origin_list[@]}"; do
    origin="${raw_origin//[[:space:]]/}"
    if [[ "$ALLOW_LOCAL_HTTP" == "1" ]]; then
      [[ "$origin" =~ ^https?://[^[:space:]]+$ ]] || fail "CSRF_TRUSTED_ORIGINS entries must be valid http(s) origins."
    else
      [[ "$origin" =~ ^https://[^[:space:]]+$ ]] || fail "CSRF_TRUSTED_ORIGINS entries must use https://."
    fi
  done
fi

if (( errors > 0 )); then
  echo "Environment validation failed with $errors error(s)." >&2
  exit 1
fi

echo "Environment validation passed ($ENV_FILE)."
