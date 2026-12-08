$ErrorActionPreference = "Stop"

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python launcher 'py' was not found. Install Python 3.11+ first."
}

if (-not (Test-Path ".venv")) {
    py -3.11 -m venv .venv
}

$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Virtual environment Python was not created at $python"
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created local .env from .env.example (paper-only, automation disabled)."
} else {
    Write-Host "Existing .env found; leaving it unchanged."
}

& $python -m pip install --upgrade pip
& $python -m pip install -e ".[dev]"
& $python -m ruff check app tests
& $python -m pytest -q

Write-Host ""
Write-Host "Setup checks passed. To start the local dashboard:"
Write-Host "  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
Write-Host "Automation remains disabled. Do not expose this local dashboard publicly."
