#!/usr/bin/env bash
# teardown.sh — Stop and optionally remove the entire stack
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "==> Stopping all containers..."
docker compose down

read -rp "Remove all data volumes too? (y/N) " answer
if [[ "$answer" =~ ^[Yy]$ ]]; then
  docker compose down -v
  echo "==> Volumes removed."
else
  echo "==> Volumes preserved. Re-run 'docker compose up' to restore the stack."
fi

echo "==> Teardown complete."
