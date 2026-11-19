#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python}"

cd "$ROOT_DIR"

"$PYTHON_BIN" -m ruff check backend
"$PYTHON_BIN" -m mypy backend/app
"$PYTHON_BIN" -m pytest

if [[ "${SKIP_FRONTEND:-0}" != "1" ]]; then
  cd "$ROOT_DIR/frontend"
  npm run lint
  CI=true npm test -- --watchAll=false
  npm run build
fi
