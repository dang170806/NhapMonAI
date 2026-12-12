param([switch]$StopDatabase)

$ErrorActionPreference = 'Continue'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$logsDir = Join-Path $projectRoot 'logs'
foreach ($name in @('backend', 'frontend')) {
    $pidFile = Join-Path $logsDir "$name.pid"
    if (-not (Test-Path -LiteralPath $pidFile)) { continue }
    $processId = [int](Get-Content -LiteralPath $pidFile -Raw)
    $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId = $processId" -ErrorAction SilentlyContinue
    $expected = if ($name -eq 'backend') { 'backend.app.main:app' } else { 'frontend/main.py' }
    if ($processInfo -and $processInfo.CommandLine -like "*$expected*") {
        Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped $name process."
    }
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
}
if ($StopDatabase) {
    Push-Location $projectRoot
    try { & docker compose -f docker-compose.yml stop db } finally { Pop-Location }
    Write-Host 'PostgreSQL stopped; Docker volume and database contents were kept.'
}
