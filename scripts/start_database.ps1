$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $projectRoot
try {
    $dockerDesktop = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
    $dockerInfo = & docker info 2>&1
    if ($LASTEXITCODE -ne 0) {
        if (Test-Path -LiteralPath $dockerDesktop) {
            Start-Process -FilePath $dockerDesktop -WindowStyle Hidden
        }
        $engineReady = $false
        for ($attempt = 0; $attempt -lt 90; $attempt++) {
            Start-Sleep -Seconds 2
            $null = & docker info 2>$null
            if ($LASTEXITCODE -eq 0) { $engineReady = $true; break }
        }
        if (-not $engineReady) {
            throw "Docker Desktop engine did not become available. Open Docker Desktop, wait until its engine is running, then rerun scripts/start_database.ps1. Last status: $dockerInfo"
        }
    }

    $envPath = Join-Path $projectRoot '.env'
    if (-not (Test-Path -LiteralPath $envPath)) {
        $secretBytes = [byte[]]::new(24)
        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($secretBytes) } finally { $rng.Dispose() }
        $password = [BitConverter]::ToString($secretBytes).Replace('-', '')
        $lines = @(
            'POSTGRES_DB=water_quality',
            'POSTGRES_USER=water_ai',
            "POSTGRES_PASSWORD=$password",
            'POSTGRES_PORT=5432',
            "DATABASE_URL=postgresql+psycopg://water_ai:$password@127.0.0.1:5432/water_quality",
            'API_HOST=127.0.0.1',
            'API_PORT=8000'
        )
        [System.IO.File]::WriteAllLines($envPath, $lines, [System.Text.UTF8Encoding]::new($false))
    }

    & docker compose -f docker-compose.yml up -d db
    if ($LASTEXITCODE -ne 0) { throw 'docker compose could not start PostgreSQL.' }

    $healthy = $false
    for ($attempt = 0; $attempt -lt 90; $attempt++) {
        Start-Sleep -Seconds 2
        $containerId = (& docker compose -f docker-compose.yml ps -q db).Trim()
        if ($containerId) {
            $health = (& docker inspect --format '{{.State.Health.Status}}' $containerId 2>$null).Trim()
            if ($health -eq 'healthy') { $healthy = $true; break }
            if ($health -eq 'unhealthy') {
                & docker compose -f docker-compose.yml logs --tail 40 db
                throw 'PostgreSQL container failed its health check.'
            }
        }
    }
    if (-not $healthy) { throw 'PostgreSQL did not become healthy within 180 seconds.' }
    Write-Host 'PostgreSQL is healthy in Docker Desktop at 127.0.0.1:5432.'
} finally {
    Pop-Location
}
