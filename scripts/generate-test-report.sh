#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

mkdir -p "$ROOT_DIR/backend/reports" "$ROOT_DIR/frontend/reports"

(
  cd "$ROOT_DIR/backend"
  pytest
)

(
  cd "$ROOT_DIR/algorithm"
  pytest -m "not performance" --junitxml="../backend/reports/algorithm-junit.xml"
)

(
  cd "$ROOT_DIR/frontend"
  npm run test:coverage
)

(
  cd "$ROOT_DIR/frontend"
  npm run test:e2e
)
