# Start the backend dev server: install deps, migrate, seed, run uvicorn.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"

Push-Location $backend
try {
    if (-not (Test-Path $python)) {
        Write-Host "Creating backend virtual environment..."
        python -m venv .venv
    }

    & $python -m pip install -r requirements.txt -r requirements-dev.txt
    if (-not (Test-Path (Join-Path $root ".env"))) {
        Copy-Item (Join-Path $root ".env.example") (Join-Path $root ".env")
        Write-Host "Created .env from .env.example"
    }

    & $python -m alembic upgrade head
    & $python -m app.seed.seed
    & $python -m uvicorn app.main:app --reload @args
}
finally {
    Pop-Location
}
