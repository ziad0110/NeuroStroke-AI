$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$stateFile = Join-Path (Get-Location) 'data/local-runtime.json'
if (-not (Test-Path -LiteralPath $stateFile)) { Write-Host 'No recorded local processes.'; return }
$runtime = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
foreach ($name in @('web', 'api')) {
    $entry = $runtime.$name
    if (-not $entry) { continue }
    $process = Get-Process -Id $entry.pid -ErrorAction SilentlyContinue
    if ($process -and $process.StartTime.ToUniversalTime().Ticks.ToString() -eq $entry.startedAtTicks) {
        Stop-Process -Id $process.Id
        Write-Host "Stopped recorded $name process."
    }
    $runtime.$name = $null
}
$runtime | ConvertTo-Json | Set-Content -Encoding utf8 -LiteralPath $stateFile
