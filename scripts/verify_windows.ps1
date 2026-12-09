$ErrorActionPreference = "Stop"
$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Virtual environment not found. Run .\scripts\setup_windows.ps1 first."
}
$logDir = Join-Path (Get-Location) "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stdout = Join-Path $logDir "verification-server.out.log"
$stderr = Join-Path $logDir "verification-server.err.log"
$server = Start-Process -FilePath $python -ArgumentList @(
    "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"
) -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
try {
    & $python scripts/verify_local.py --http --base-url "http://127.0.0.1:8000"
    if ($LASTEXITCODE -ne 0) { throw "Local HTTP verification failed. Inspect .\logs." }
} finally {
    if ($server -and -not $server.HasExited) {
        Stop-Process -Id $server.Id -Force
    }
}
Write-Host "HTTP smoke test completed."
Write-Host "For the visual browser check, run .\scripts\start_windows.ps1 and open http://127.0.0.1:8000."
