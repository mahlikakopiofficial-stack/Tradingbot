$ErrorActionPreference = "Stop"
$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Virtual environment not found. Run .\scripts\setup_windows.ps1 first."
}
if (-not (Test-Path ".env")) {
    throw "Local .env not found. Run .\scripts\setup_windows.ps1 first."
}
Write-Host "Starting MAHLIKA Institutional Trader at http://127.0.0.1:8000"
Write-Host "Paper-only mode. Automatic entries remain disabled."
Write-Host "Keep this PowerShell window open while using the dashboard."
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
