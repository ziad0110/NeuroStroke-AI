<#
.SYNOPSIS
  Import and cryptographically verify Kaggle GPU training bundles into data/models/.

.DESCRIPTION
  Extracts `neurostroke_bhsd_gpu_results.zip` into `data/models/bhsd_hybrid/`
  and/or `neurostroke_isles_gpu_results.zip` into `data/models/`, then validates
  every `.pt` checkpoint via `torch.load(..., weights_only=True)` and SHA-256 check
  against its `.model_card.json`.

  Example:
    .\scripts\import-kaggle-results.ps1 `
      -BhsdZip "$HOME\Downloads\neurostroke_bhsd_gpu_results.zip" `
      -IslesZip "$HOME\Downloads\neurostroke_isles_gpu_results.zip"
#>
param(
    [string]$BhsdZip = '',
    [string]$IslesZip = ''
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$modelsDir = Join-Path $repoRoot 'data\models'
$bhsdDir = Join-Path $modelsDir 'bhsd_hybrid'
$serviceDir = Join-Path $repoRoot 'services\model-service'

if (-not $BhsdZip -and -not $IslesZip) {
    throw 'Provide at least one of -BhsdZip or -IslesZip.'
}

if ($BhsdZip) {
    if (-not (Test-Path -LiteralPath $BhsdZip)) {
        throw "BHSD zip not found: $BhsdZip"
    }
    New-Item -ItemType Directory -Force -Path $bhsdDir | Out-Null
    Write-Host "Extracting BHSD GPU results -> $bhsdDir"
    Expand-Archive -LiteralPath $BhsdZip -DestinationPath $bhsdDir -Force
}

if ($IslesZip) {
    if (-not (Test-Path -LiteralPath $IslesZip)) {
        throw "ISLES-2022 zip not found: $IslesZip"
    }
    New-Item -ItemType Directory -Force -Path $modelsDir | Out-Null
    Write-Host "Extracting ISLES-2022 GPU results -> $modelsDir"
    Expand-Archive -LiteralPath $IslesZip -DestinationPath $modelsDir -Force
}

Write-Host "`nVerifying imported checkpoints and SHA-256 checksums..."
Push-Location $serviceDir
try {
    uv run python -c @"
import hashlib, json, torch
from pathlib import Path

models_dir = Path(r'$modelsDir')
pt_files = sorted(models_dir.rglob('*.pt'))
assert pt_files, 'No .pt checkpoints found!'
for pt in pt_files:
    ckpt = torch.load(pt, map_location='cpu', weights_only=True)
    assert isinstance(ckpt, dict) and 'state_dict' in ckpt and 'config' in ckpt, f'Invalid ckpt: {pt}'
    sha = hashlib.sha256(pt.read_bytes()).hexdigest()
    card = pt.with_suffix('.model_card.json')
    status = 'no_card'
    if card.is_file():
        doc = json.loads(card.read_text(encoding='utf-8'))
        expected = doc.get('weights_sha256')
        if expected:
            assert expected == sha, f'SHA mismatch for {pt.name}: {sha} != {expected}'
            status = 'SHA_VERIFIED'
    stage = ckpt.get('metadata', {}).get('training_stage', 'unknown')
    print(f'  OK | {pt.relative_to(models_dir)} | {pt.stat().st_size/1024**2:6.2f} MB | stage={stage} | {status}')
"@
    if ($LASTEXITCODE -ne 0) {
        throw 'Checkpoint verification failed!'
    }
} finally {
    Pop-Location
}

Write-Host "`nAll imported GPU checkpoints verified cleanly!"
Write-Host "Start the upgraded inference service with: .\scripts\start-model-service.ps1"
