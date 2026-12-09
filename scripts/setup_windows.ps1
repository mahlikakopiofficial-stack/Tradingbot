param(
    [switch]$WithMt5
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python launcher 'py' was not found. Install Python 3.11 or newer."
}

$pythonVersion = $null
try {
    $pythonVersion = & py -3.11 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
    if ($LASTEXITCODE -ne 0) { throw "Python 3.11 not installed" }
    $pythonSelector = "-3.11"
} catch {
    $pythonVersion = & py -3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
    if ($LASTEXITCODE -ne 0) {
        throw "Install Python 3.11+ from python.org, then reopen PowerShell."
    }
    $parts = $pythonVersion.Split(".")
    if ([int]$parts[0] -lt 3 -or ([int]$parts[0] -eq 3 -and [int]$parts[1] -lt 11)) {
        throw "Python 3.11 or newer is required. Found $pythonVersion."
    }
    $pythonSelector = "-3"
}

Write-Host "Using Python $pythonVersion"
if (-not (Test-Path ".venv")) {
    & py $pythonSelector -m venv .venv
}
$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Virtual environment Python was not created at $python"
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created local .env from .env.example."
}

# Preserve other local settings but enforce a local-only paper configuration.
$envLines = @(Get-Content ".env")
function Set-LocalEnvValue([string]$Key, [string]$Value) {
    $pattern = "^" + [regex]::Escape($Key) + "="
    $found = $false
    for ($i = 0; $i -lt $envLines.Count; $i++) {
        if ($envLines[$i] -match $pattern) {
            $envLines[$i] = "$Key=$Value"
            $found = $true
        }
    }
    if (-not $found) { $script:envLines += "$Key=$Value" }
}
Set-LocalEnvValue "HOST" "127.0.0.1"
Set-LocalEnvValue "PAPER_ONLY" "true"
Set-LocalEnvValue "AUTO_TRADE_ENABLED" "false"
Set-LocalEnvValue "FX_PROVIDER" "public"
Set-LocalEnvValue "INITIAL_EQUITY" "1000"
Set-LocalEnvValue "DATABASE_PATH" "data/mahlika-paper-1000.db"
Set-LocalEnvValue "MARKET_TIMEFRAMES" "1,5,15,30,60,240,D,W"
[System.IO.File]::WriteAllLines(".env", $envLines, [System.Text.UTF8Encoding]::new($false))

& $python -m pip install --upgrade pip
if ($WithMt5) {
    & $python -m pip install -e ".[dev,mt5]"
} else {
    & $python -m pip install -e ".[dev]"
}
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }

& $python -m ruff check app tests scripts
if ($LASTEXITCODE -ne 0) { throw "Ruff checks failed." }
& $python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Pytest failed." }
& $python scripts/verify_local.py --database-only
if ($LASTEXITCODE -ne 0) { throw "SQLite backup/restore verification failed." }

Write-Host ""
Write-Host "Local setup and automated checks passed."
Write-Host "Safe configuration: HOST=127.0.0.1, PAPER_ONLY=true, AUTO_TRADE_ENABLED=false, INITIAL_EQUITY=1000, FX_PROVIDER=public."
Write-Host "Start the dashboard with: .\scripts\start_windows.ps1"
Write-Host "Do not expose this local dashboard to the internet or enter exchange trading keys."
