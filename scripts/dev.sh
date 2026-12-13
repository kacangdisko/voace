#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "Starting Voace FastAPI backend on http://localhost:8000 ..."
"$ROOT/.venv/bin/uvicorn" app.server:app --reload --port 8000 &
BACK_PID=$!

echo "Starting Voace Next.js dev server on http://localhost:3000 ..."
npm --prefix "$ROOT/web" run dev &
FRONT_PID=$!

cleanup() {
  kill "$BACK_PID" "$FRONT_PID" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

wait
