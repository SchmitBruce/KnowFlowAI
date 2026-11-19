#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: Docker is not installed or not in PATH." >&2
  exit 1
fi

if [[ ! -f .env ]]; then
  echo "Error: .env is missing. Copy .env.example to .env and configure provider keys." >&2
  exit 1
fi

if docker compose version >/dev/null 2>&1; then
  COMPOSE=(docker compose)
else
  COMPOSE=(docker-compose)
fi

"${COMPOSE[@]}" config >/dev/null
"${COMPOSE[@]}" up -d --build

for _ in {1..60}; do
  if curl --fail --silent http://127.0.0.1/health >/dev/null; then
    break
  fi
  sleep 2
done

curl --fail --silent http://127.0.0.1/health >/dev/null
curl --fail --silent http://127.0.0.1:8000/api/health >/dev/null

echo "KnowFlow AI is running at http://127.0.0.1/"
