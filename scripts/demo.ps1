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

Write-Host "=== 1. Bring up Postgres, create tables, start the mock CRM, seed it ===" -ForegroundColor Cyan
docker-compose up -d
Start-Sleep -Seconds 5
& $python -m syncer.cli init-db
$mockCrm = Start-Process -FilePath $python -ArgumentList "-m", "mock_crm.app" -PassThru -WindowStyle Minimized
Start-Sleep -Seconds 2
& $python -m scripts.generate_crm_seed

Write-Host "`n=== 2. Initial full sync -- contacts, companies, and deals ===" -ForegroundColor Cyan
& $python -m syncer.cli sync --full

Write-Host "`n=== 3. Mutate the CRM: updates, a soft delete, a new deal, schema drift, blank emails ===" -ForegroundColor Cyan
& $python -m scripts.mutate_demo_data

Write-Host "`n=== 4. Incremental sync -- only changed records, backoff kicks in, soft delete lands ===" -ForegroundColor Cyan
Write-Host "    (on camera: point out the 429/backoff log lines and the unmapped-field warning)" -ForegroundColor DarkGray
& $python -m syncer.cli sync

Write-Host "`n=== 5. What's in the manual review queue (blank-email contacts) ===" -ForegroundColor Cyan
& $python -m syncer.cli review list

Write-Host "`n=== 6. Sync run history ===" -ForegroundColor Cyan
& $python -m syncer.cli runs list

Write-Host "`n=== Done. Stopping the mock CRM. ===" -ForegroundColor Green
if ($mockCrm -and -not $mockCrm.HasExited) {
    Stop-Process -Id $mockCrm.Id -Force
}
