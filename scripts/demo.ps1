# Reproduces the exact sequence used for the README GIF. Run this while
# screen-recording (e.g. ScreenToGif for the short hero GIF) rather than
# improvising a live demo.
#
# Usage: powershell -ExecutionPolicy Bypass -File scripts/demo.ps1

$ErrorActionPreference = "Stop"

Set-Location (Split-Path -Parent $PSScriptRoot)

$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "No .venv found -- create one first: python -m venv .venv; .venv\Scripts\pip install -r requirements.txt" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path ".env")) {
    Write-Host "No .env found -- copying .env.example. If port 5432 is already in use on" -ForegroundColor Yellow
    Write-Host "this machine (a common conflict -- see README), edit .env's POSTGRES_PORT" -ForegroundColor Yellow
    Write-Host "and DATABASE_URL to a free port (e.g. 5442) before re-running." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
}

$mockCrm = $null

function Fail($message) {
    Write-Host "`n$message" -ForegroundColor Red
    if ($mockCrm -and -not $mockCrm.HasExited) {
        Stop-Process -Id $mockCrm.Id -Force
    }
    exit 1
}

function Invoke-PythonStep($description, $arguments) {
    Write-Host "`n=== $description ===" -ForegroundColor Cyan
    & $python @arguments
    if ($LASTEXITCODE -ne 0) {
        Fail "Step failed: $description (exit code $LASTEXITCODE). See the traceback above -- a Postgres auth/connection error usually means .env's DATABASE_URL port doesn't match the container actually listening (check docker-compose ps and .env's POSTGRES_PORT)."
    }
}

Write-Host "=== 1. Bring up Postgres and wait for it to report healthy ===" -ForegroundColor Cyan
docker-compose up -d
if ($LASTEXITCODE -ne 0) {
    Fail "docker-compose up -d failed (exit code $LASTEXITCODE)."
}

$healthy = $false
for ($i = 0; $i -lt 20; $i++) {
    $status = docker-compose ps --format json 2>$null | ConvertFrom-Json | Select-Object -ExpandProperty Health -First 1
    if ($status -eq "healthy") { $healthy = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $healthy) {
    Fail "Postgres never reported healthy after 40s. If another Postgres (or a leftover container) is already bound to the port in .env's DATABASE_URL, override POSTGRES_PORT in .env to a free port and update DATABASE_URL to match, then re-run."
}

Invoke-PythonStep "Create the internal database tables" @("-m", "syncer.cli", "init-db")

$mockCrm = Start-Process -FilePath $python -ArgumentList "-m", "mock_crm.app" -PassThru -WindowStyle Minimized
Start-Sleep -Seconds 2

Invoke-PythonStep "Seed the mock CRM with synthetic contacts/companies/deals" @("-m", "scripts.generate_crm_seed")
Invoke-PythonStep "Initial full sync -- contacts, companies, and deals" @("-m", "syncer.cli", "sync", "--full")

Write-Host "`n=== Mutate the CRM: updates, a soft delete, a new deal, schema drift, blank emails ===" -ForegroundColor Cyan
& $python -m scripts.mutate_demo_data
if ($LASTEXITCODE -ne 0) {
    Fail "scripts.mutate_demo_data failed (exit code $LASTEXITCODE)."
}

Write-Host "`n=== Incremental sync -- only changed records, backoff kicks in, soft delete lands ===" -ForegroundColor Cyan
Write-Host "    (on camera: point out the 429/backoff log lines and the unmapped-field warning)" -ForegroundColor DarkGray
Invoke-PythonStep "Incremental sync" @("-m", "syncer.cli", "sync")
Invoke-PythonStep "What's in the manual review queue (blank-email contacts)" @("-m", "syncer.cli", "review", "list")
Invoke-PythonStep "Sync run history" @("-m", "syncer.cli", "runs", "list")

Write-Host "`n=== Done. Stopping the mock CRM. ===" -ForegroundColor Green
if ($mockCrm -and -not $mockCrm.HasExited) {
    Stop-Process -Id $mockCrm.Id -Force
}
