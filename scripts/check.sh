#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Prefer the project virtualenv, the same way check.ps1 does. Falling back to a
# bare `python` picks up whatever is first on PATH (here a global 3.13 without
# ruff or pytest), which fails with "No module named ruff" instead of a hint.
if [[ -z "${PYTHON_BIN:-}" ]]; then
  if [[ -x "$ROOT_DIR/.venv/Scripts/python.exe" ]]; then
    PYTHON_BIN="$ROOT_DIR/.venv/Scripts/python.exe"
  elif [[ -x "$ROOT_DIR/.venv/bin/python" ]]; then
    PYTHON_BIN="$ROOT_DIR/.venv/bin/python"
  else
    PYTHON_BIN="python"
  fi
fi

cd "$ROOT_DIR"

"$PYTHON_BIN" -m ruff check backend
"$PYTHON_BIN" -m mypy backend/app

# Same reasoning as check.ps1: pytest's default temp tree lives outside the repo
# and can be unusable (ACL, delete guard). Pass PYTEST_BASETEMP to use a fresh
# directory instead; nothing is set by default.
PYTEST_ARGS=()
if [[ -n "${PYTEST_BASETEMP:-}" ]]; then
  PYTEST_ARGS+=("--basetemp=$PYTEST_BASETEMP")
fi
# Coverage matches the CI job, so a local pass means a green pipeline.
"$PYTHON_BIN" -m pytest \
  --cov=app --cov-report=term-missing --cov-fail-under=85 \
  ${PYTEST_ARGS[@]+"${PYTEST_ARGS[@]}"}

if [[ "${SKIP_FRONTEND:-0}" != "1" ]]; then
  cd "$ROOT_DIR/frontend"
  npm run lint
  CI=true npm test -- --watchAll=false
  npm run build

  # Opt-in for the same reason as -RunE2E in check.ps1: it needs a browser.
  if [[ "${RUN_E2E:-0}" == "1" ]]; then
    npm run test:e2e
  fi
fi
