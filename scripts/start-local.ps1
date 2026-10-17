param([switch]$Restart, [switch]$Build)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$repoRoot = (Get-Location).Path
$stateFile = Join-Path $repoRoot 'data/local-runtime.json'
$runtime = @{ api = $null; web = $null }
if (Test-Path -LiteralPath $stateFile) {
    $previous = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
    foreach ($name in @('api', 'web')) { $runtime[$name] = $previous.$name }
}
function Test-RecordedProcess($entry) {
    if (-not $entry) { return $false }
    $process = Get-Process -Id $entry.pid -ErrorAction SilentlyContinue
    return $process -and $process.StartTime.ToUniversalTime().Ticks.ToString() -eq $entry.startedAtTicks
}
function Stop-Recorded($name) {
    $entry = $runtime[$name]
    if (Test-RecordedProcess $entry) { Stop-Process -Id $entry.pid; Wait-Process -Id $entry.pid -Timeout 15 -ErrorAction SilentlyContinue }
    $runtime[$name] = $null
}
function Save-State { $runtime | ConvertTo-Json | Set-Content -Encoding utf8 -LiteralPath $stateFile }
function Get-Owner($port) { return (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess }
function Wait-Ready($url) {
    $deadline = (Get-Date).AddSeconds(45)
    do {
        try { if ((Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 2).StatusCode -eq 200) { return } } catch { }
        Start-Sleep -Milliseconds 300
    } while ((Get-Date) -lt $deadline)
    throw "Readiness failed: $url. Inspect data/logs/."
}
New-Item -ItemType Directory -Force -Path (Join-Path $repoRoot 'data/logs') | Out-Null
if (-not (Test-Path -LiteralPath '.env')) { throw 'Run scripts/setup-local.ps1 first to install dependencies and create local secrets.' }
if ($Restart) { Stop-Recorded 'web'; Stop-Recorded 'api'; Save-State }
if ($Build -and (Test-RecordedProcess $runtime.web)) { Stop-Recorded 'web'; Save-State }
foreach ($service in @(@{ Name = 'api'; Port = 8000 }, @{ Name = 'web'; Port = 3000 })) {
    $owner = Get-Owner $service.Port
    if ($owner -and (-not (Test-RecordedProcess $runtime[$service.Name]) -or $owner -ne $runtime[$service.Name].pid)) {
        throw "Port $($service.Port) belongs to an unrecorded process. No process was stopped."
    }
}
if (-not (Get-Owner 8000)) {
    uv run --directory services/api alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Database migration failed' }
    $apiDirectory = Join-Path $repoRoot 'services/api'
    Start-Process -FilePath (Join-Path $apiDirectory '.venv/Scripts/python.exe') -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000', '--no-access-log' -WorkingDirectory $apiDirectory -WindowStyle Hidden -RedirectStandardOutput (Join-Path $repoRoot 'data/logs/api.out.log') -RedirectStandardError (Join-Path $repoRoot 'data/logs/api.err.log') | Out-Null
    Wait-Ready 'http://127.0.0.1:8000/api/v1/ready'
    $apiProcess = Get-Process -Id (Get-Owner 8000)
    $runtime.api = @{ pid = $apiProcess.Id; startedAtTicks = $apiProcess.StartTime.ToUniversalTime().Ticks.ToString() }
    Save-State
}
if ($Build -or -not (Test-Path -LiteralPath 'apps/web/.next/standalone/apps/web/server.js')) {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'Web production build failed' }
}
if (-not (Get-Owner 3000)) {
    $webProcess = Start-Process -FilePath 'node.exe' -ArgumentList 'scripts/start-web.mjs' -WorkingDirectory $repoRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $repoRoot 'data/logs/web.out.log') -RedirectStandardError (Join-Path $repoRoot 'data/logs/web.err.log') -PassThru
    $runtime.web = @{ pid = $webProcess.Id; startedAtTicks = $webProcess.StartTime.ToUniversalTime().Ticks.ToString() }
    Save-State
    Wait-Ready 'http://127.0.0.1:3000/login'
}
Write-Host 'NeuroStroke is running at http://localhost:3000 (API: http://localhost:8000).'
