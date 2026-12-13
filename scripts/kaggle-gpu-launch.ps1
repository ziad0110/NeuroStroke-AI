<#
.SYNOPSIS
  Automated Kaggle 16 GB GPU launcher, status monitor, and result puller for NeuroStroke AI.

.DESCRIPTION
  Supports both modern Kaggle API Tokens (`KGAT_...` in `$HOME\.kaggle\access_token` or `$env:KAGGLE_API_TOKEN`)
  and legacy `$HOME\.kaggle\kaggle.json`.

  Examples:
    .\scripts\kaggle-gpu-launch.ps1 -Action push   -Target all
    .\scripts\kaggle-gpu-launch.ps1 -Action status -Target all
    .\scripts\kaggle-gpu-launch.ps1 -Action pull   -Target all
#>
param(
    [ValidateSet('push', 'status', 'pull')]
    [string]$Action = 'push',

    [ValidateSet('all', 'bhsd', 'isles')]
    [string]$Target = 'all'
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$tokenFile = Join-Path $HOME '.kaggle\access_token'
$kaggleJson = Join-Path $HOME '.kaggle\kaggle.json'

if (-not $env:KAGGLE_API_TOKEN -and (Test-Path -LiteralPath $tokenFile)) {
    $env:KAGGLE_API_TOKEN = [System.IO.File]::ReadAllText($tokenFile).Trim()
}

if (-not $env:KAGGLE_API_TOKEN -and -not (Test-Path -LiteralPath $kaggleJson)) {
    throw @"
Kaggle credentials not found.
Provide either:
  1) Modern API Token (KGAT_...) saved at: $tokenFile  (or env KAGGLE_API_TOKEN)
  2) Legacy kaggle.json saved at: $kaggleJson
Get a token at https://www.kaggle.com/settings/api
"@
}

if (-not (Get-Command uvx -ErrorAction SilentlyContinue)) {
    throw "uvx was not found on PATH. Install uv first."
}

function Invoke-Kaggle {
    param([string[]]$ArgsList)
    & uvx --with six --from "kaggle>=1.8.0" kaggle @ArgsList
    if ($LASTEXITCODE -ne 0) {
        throw "Kaggle CLI command failed with exit code ${LASTEXITCODE}: $($ArgsList -join ' ')"
    }
}

# Auto-detect Kaggle username via authenticated KaggleApi (works for both KGAT tokens and kaggle.json)
$username = (& uvx --with six --from "kaggle>=1.8.0" python -c "from kaggle.api.kaggle_api_extended import KaggleApi; api=KaggleApi(); api.authenticate(); print(api.config_values.get('username',''))" | Select-Object -Last 1).Trim()
if ($LASTEXITCODE -ne 0 -or -not $username) {
    if (Test-Path -LiteralPath $kaggleJson) {
        $username = (Get-Content -LiteralPath $kaggleJson -Raw | ConvertFrom-Json).username
    }
}
if (-not $username) {
    throw "Could not determine Kaggle username from credentials."
}
Write-Host "Authenticated Kaggle account: $username"

$jobs = @()
if ($Target -in @('all', 'bhsd')) {
    $jobs += @{
        Name           = 'BHSD Hybrid CNN+ViT (MoE + 5-Fold CV + Multi-Label)'
        Slug           = 'neurostroke-bhsd-hybrid-cnn-vit-gpu'
        Title          = 'NeuroStroke BHSD Hybrid CNN-ViT GPU'
        NotebookPath   = Join-Path $repoRoot 'training\bhsd\Train_BHSD_Hybrid_CNN_ViT_Research_Kaggle.ipynb'
        DatasetSources = @()
        ZipName        = 'neurostroke_bhsd_gpu_results.zip'
    }
}
if ($Target -in @('all', 'isles')) {
    $jobs += @{
        Name           = 'ISLES-2022 HybridResUNet3DViT + ResUNet3D Ablation'
        Slug           = 'neurostroke-isles-2022-hybrid-3d-gpu'
        Title          = 'NeuroStroke ISLES-2022 Hybrid 3D GPU'
        NotebookPath   = Join-Path $repoRoot 'training\isles2022\Train_ISLES2022_Hybrid3D_Research_Kaggle.ipynb'
        DatasetSources = @('orvile/isles-2022-brain-stoke-dataset')
        ZipName        = 'neurostroke_isles_gpu_results.zip'
    }
}

$stagingRoot = Join-Path $repoRoot 'data\kaggle_runs'
New-Item -ItemType Directory -Force -Path $stagingRoot | Out-Null
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

foreach ($job in $jobs) {
    $kernelId = "$username/$($job.Slug)"
    $stageDir = Join-Path $stagingRoot $job.Slug
    New-Item -ItemType Directory -Force -Path $stageDir | Out-Null

    if ($Action -eq 'push') {
        Write-Host "`n=== Pushing to Kaggle 16 GB GPU: $($job.Name) ($kernelId) ==="
        if (-not (Test-Path -LiteralPath $job.NotebookPath)) {
            throw "Notebook not found: $($job.NotebookPath). Run training/build_research_notebooks.py first."
        }
        $nbFile = Split-Path -Leaf $job.NotebookPath
        Copy-Item -LiteralPath $job.NotebookPath -Destination (Join-Path $stageDir $nbFile) -Force

        $meta = [ordered]@{
            id                  = $kernelId
            title               = $job.Title
            code_file           = $nbFile
            language            = 'python'
            kernel_type         = 'notebook'
            is_private          = $true
            enable_gpu          = $true
            machine_shape       = 'NvidiaTeslaT4'
            enable_tpu          = $false
            enable_internet     = $true
            dataset_sources     = @($job.DatasetSources)
            competition_sources = @()
            kernel_sources      = @()
            model_sources       = @()
        }
        $metaPath = Join-Path $stageDir 'kernel-metadata.json'
        $metaJson = $meta | ConvertTo-Json -Depth 5
        [System.IO.File]::WriteAllText($metaPath, $metaJson, $utf8NoBom)

        Invoke-Kaggle -ArgsList @('kernels', 'push', '-p', $stageDir, '--accelerator', 'NvidiaTeslaT4')
        Write-Host "Submitted! Live notebook URL: https://www.kaggle.com/code/$kernelId"
    }
    elseif ($Action -eq 'status') {
        Write-Host "`n=== Status: $kernelId ==="
        Invoke-Kaggle -ArgsList @('kernels', 'status', $kernelId)
    }
    elseif ($Action -eq 'pull') {
        $outDir = Join-Path $stagingRoot ($job.Slug + '_output')
        New-Item -ItemType Directory -Force -Path $outDir | Out-Null
        Write-Host "`n=== Downloading Kaggle GPU output: $kernelId -> $outDir ==="
        Invoke-Kaggle -ArgsList @('kernels', 'output', $kernelId, '-p', $outDir)
        $zipCandidate = Join-Path $outDir $job.ZipName
        if (Test-Path -LiteralPath $zipCandidate) {
            Write-Host "Downloaded bundle: $zipCandidate"
        } else {
            Write-Warning "Expected $($job.ZipName) was not found in $outDir; check if kernel finished cleanly."
        }
    }
}

if ($Action -eq 'pull') {
    $bhsdZip = Join-Path $stagingRoot 'neurostroke-bhsd-hybrid-cnn-vit-gpu_output\neurostroke_bhsd_gpu_results.zip'
    $islesZip = Join-Path $stagingRoot 'neurostroke-isles-2022-hybrid-3d-gpu_output\neurostroke_isles_gpu_results.zip'
    $importArgs = @{}
    if (Test-Path -LiteralPath $bhsdZip) { $importArgs['BhsdZip'] = $bhsdZip }
    if (Test-Path -LiteralPath $islesZip) { $importArgs['IslesZip'] = $islesZip }
    if ($importArgs.Count -gt 0) {
        Write-Host "`nImporting verified GPU results into data/models/..."
        & (Join-Path $PSScriptRoot 'import-kaggle-results.ps1') @importArgs
    }
}
