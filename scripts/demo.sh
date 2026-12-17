#!/usr/bin/env bash
# Start the full stack (backend + frontend) for local development.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

if [[ ! -x "backend/.venv/bin/python" ]]; then
  echo "Creating backend virtual environment..." >&2
  python3 -m venv backend/.venv
  (cd backend && .venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt)
fi
if [[ ! -d "frontend/node_modules" ]]; then
  echo "Installing frontend dependencies..." >&2
  (cd frontend && npm install)
fi
if [[ ! -f ".env" ]]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

(
  cd backend
  .venv/bin/python -m alembic upgrade head
  .venv/bin/python -m app.seed.seed || true
)

backend_pid=""
frontend_pid=""
cleanup() {
  [[ -n "$backend_pid" ]] && kill "$backend_pid" 2>/dev/null || true
  [[ -n "$frontend_pid" ]] && kill "$frontend_pid" 2>/dev/null || true
  exit 0
}
trap cleanup EXIT

echo "Starting backend on http://localhost:8000 ..."
(
  cd backend
  .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
) &
backend_pid=$!

for _ in $(seq 1 90); do
  if backend/.venv/bin/python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health', timeout=1)" >/dev/null 2>&1; then break; fi
  sleep 1
done

echo "Starting frontend dev server on http://localhost:5173 ..."
(
  cd frontend
  npm run dev
) &
frontend_pid=$!

# Keep the parent alive until both servers stop.
wait || true
