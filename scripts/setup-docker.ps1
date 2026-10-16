$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
function New-ResearchSecret {
    $randomBytes = New-Object byte[] 32
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $generator.GetBytes($randomBytes)
    $generator.Dispose()
    return [BitConverter]::ToString($randomBytes).Replace('-', '').ToLowerInvariant()
}
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
$envContent = Get-Content -LiteralPath '.env' -Raw
foreach ($secretName in @('SECRET_KEY', 'POSTGRES_PASSWORD', 'MINIO_ROOT_USER', 'MINIO_ROOT_PASSWORD')) {
    if ($envContent -notmatch "(?m)^$secretName=.+$") {
        $secretValue = New-ResearchSecret
        if ($envContent -match "(?m)^$secretName=") {
            $envContent = $envContent -replace "(?m)^$secretName=.*$", "$secretName=$secretValue"
        } else {
            $envContent += "`n$secretName=$secretValue"
        }
    }
}
[System.IO.File]::WriteAllText((Join-Path (Get-Location) '.env'), $envContent, (New-Object System.Text.UTF8Encoding $false))
docker compose up --build -d
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed; ensure Docker Desktop is running with Linux containers.' }
Write-Host 'Open http://localhost:3000. API docs: http://localhost:8000/docs'
