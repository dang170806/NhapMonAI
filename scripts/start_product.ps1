$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $projectRoot

& (Join-Path $PSScriptRoot 'start_database.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Could not start PostgreSQL.' }
& (Join-Path $projectRoot 'venv/Scripts/python.exe') -m backend.app.database.init_db
if ($LASTEXITCODE -ne 0) { throw 'Database initialization failed.' }

$healthUri = 'http://127.0.0.1:8000/api/v1/health'
$logsDir = Join-Path $projectRoot 'logs'
New-Item -ItemType Directory -Force -Path $logsDir | Out-Null
$apiReady = $false
try {
    $health = Invoke-RestMethod -Uri $healthUri -TimeoutSec 2
    $apiReady = $health.database -eq 'connected'
} catch { $apiReady = $false }

if (-not $apiReady) {
    $python = Join-Path $projectRoot 'venv/Scripts/python.exe'
    $backendProcess = Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port','8000') `
        -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logsDir 'backend.log') `
        -RedirectStandardError (Join-Path $logsDir 'backend-error.log')
    Set-Content -Path (Join-Path $logsDir 'backend.pid') -Value $backendProcess.Id -NoNewline
}

$ready = $false
for ($attempt = 0; $attempt -lt 120; $attempt++) {
    Start-Sleep -Seconds 2
    try {
        $health = Invoke-RestMethod -Uri $healthUri -TimeoutSec 2
        if ($health.database -eq 'connected' -and $health.loaded_models -ge 3) { $ready = $true; break }
    } catch { }
}
if (-not $ready) {
    $errorLog = Join-Path $projectRoot 'logs/backend-error.log'
    if (Test-Path $errorLog) { Get-Content $errorLog -Tail 40 }
    throw 'Backend did not become healthy with the expected models. Review logs/backend-error.log.'
}

$python = Join-Path $projectRoot 'venv/Scripts/python.exe'
$frontendProcess = Start-Process -FilePath $python -ArgumentList @('frontend/main.py') -WorkingDirectory $projectRoot -PassThru
Set-Content -Path (Join-Path $logsDir 'frontend.pid') -Value $frontendProcess.Id -NoNewline
Write-Host 'Product started.'
Write-Host 'API: http://127.0.0.1:8000/docs'
Write-Host 'Database: Docker Desktop PostgreSQL on 127.0.0.1:5432'
Write-Host ("Models loaded: {0}" -f $health.loaded_models)
