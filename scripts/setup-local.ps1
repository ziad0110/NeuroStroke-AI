$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory -Force -Path 'data' | Out-Null
if (-not (Test-Path -LiteralPath '.env')) {
    $secretBytes = New-Object byte[] 32
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $generator.GetBytes($secretBytes)
    $generator.Dispose()
    $sessionSecret = [BitConverter]::ToString($secretBytes).Replace('-', '').ToLowerInvariant()
    $localEnvironment = "SECRET_KEY=$sessionSecret`nDEMO_MODE=true`nDATABASE_URL=sqlite:///../../data/local.db`nSTORAGE_BACKEND=local`nJOB_BACKEND=thread"
    [System.IO.File]::WriteAllText((Join-Path (Get-Location) '.env'), $localEnvironment, (New-Object System.Text.UTF8Encoding $false))
}
npm ci
if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
Push-Location services/api
try {
    uv sync --frozen --python 3.12
    if ($LASTEXITCODE -ne 0) { throw 'uv sync failed' }
    uv run alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Migration failed' }
} finally { Pop-Location }
Write-Host 'Ready. Terminal 1: cd services/api; uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log'
Write-Host 'Terminal 2: npm run dev'
