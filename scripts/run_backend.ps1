$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $projectRoot
if (-not (Test-Path '.env')) { throw 'Run scripts/start_database.ps1 first to create the local environment file.' }
& (Join-Path $projectRoot 'venv/Scripts/python.exe') -m backend.app.database.init_db
if ($LASTEXITCODE -ne 0) { throw 'Database schema initialization failed.' }
& (Join-Path $projectRoot 'venv/Scripts/python.exe') -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
