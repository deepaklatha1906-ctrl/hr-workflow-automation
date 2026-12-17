# Run the backend test suite.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "Missing $python. Run scripts\dev.ps1 once to create the environment."
}

Push-Location $backend
try {
    & $python -m pytest @args
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
