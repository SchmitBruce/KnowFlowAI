#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
if [[ -z "${REACT_APP_API_BASE_URL:-}" ]]; then
  export REACT_APP_API_BASE_URL="http://127.0.0.1:8000"
fi

exec npm start
