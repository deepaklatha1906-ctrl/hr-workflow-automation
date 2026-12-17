#!/usr/bin/env bash
# Start the backend dev server: install deps, migrate, seed, run uvicorn.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root/backend"

if [[ ! -x ".venv/bin/python" ]]; then
    echo "Creating backend virtual environment..."
    python3 -m venv .venv
fi

.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt
if [[ ! -f "$root/.env" ]]; then
    cp "$root/.env.example" "$root/.env"
    echo "Created .env from .env.example"
fi

.venv/bin/python -m alembic upgrade head
.venv/bin/python -m app.seed.seed
exec .venv/bin/python -m uvicorn app.main:app --reload "$@"
