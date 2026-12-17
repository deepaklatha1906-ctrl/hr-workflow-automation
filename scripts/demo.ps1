# Start the full stack (backend + frontend) for local development.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$python = Join-Path $backend ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Host "Creating backend virtual environment..." -ForegroundColor Cyan
    Push-Location $backend
    python -m venv .venv
    Pop-Location
    Push-Location $backend
    & $python -m pip install -r requirements.txt -r requirements-dev.txt
    Pop-Location
}

if (-not (Test-Path (Join-Path $frontend "node_modules"))) {
    Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
    Push-Location $frontend
    npm install
    Pop-Location
}

if (-not (Test-Path (Join-Path $root ".env"))) {
    Copy-Item (Join-Path $root ".env.example") (Join-Path $root ".env")
    Write-Host "Created .env from .env.example"
}

Push-Location $backend
try {
    & $python -m alembic upgrade head
    & $python -m app.seed.seed
}
finally {
    Pop-Location
}

$backendProcess = $null
$frontendProcess = $null
try {
    Write-Host "Starting backend on http://localhost:8000 ..." -ForegroundColor Cyan
    $backendProcess = Start-Process -FilePath $python -ArgumentList @(
        "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"
    ) -WorkingDirectory $backend -PassThru -WindowStyle Hidden

    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Seconds 1
        try {
            $null = Invoke-RestMethod -Uri "http://localhost:8000/api/v1/health" -TimeoutSec 2
            break
        } catch { }
    }

    Write-Host "Starting frontend dev server on http://localhost:5173 ..." -ForegroundColor Cyan
    $frontendProcess = Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev") -WorkingDirectory $frontend -PassThru -WindowStyle Hidden
} finally {
    if ($backendProcess) {
        Stop-Process -Id $backendProcess.Id -Force -ErrorAction SilentlyContinue
    }
    if ($frontendProcess) {
        Stop-Process -Id $frontendProcess.Id -Force -ErrorAction SilentlyContinue
    }
}
