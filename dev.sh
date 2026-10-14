#!/usr/bin/env sh
# macOS and Linux launcher. Windows: run `dev` (dev.cmd). The logic lives in scripts/dev/dev.mjs.
command -v node >/dev/null 2>&1 || { echo "Node.js 20.19+ is required: https://nodejs.org/" >&2; exit 1; }
exec node "$(dirname "$0")/scripts/dev/dev.mjs" "$@"
