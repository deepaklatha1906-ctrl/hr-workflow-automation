#!/usr/bin/env bash
# Run the backend test suite.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root/backend"

if [[ ! -x ".venv/bin/python" ]]; then
    echo "Missing backend/.venv. Run scripts/dev.sh once to create it." >&2
    exit 1
fi

exec .venv/bin/python -m pytest "$@"
