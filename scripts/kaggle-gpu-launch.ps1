<#
.SYNOPSIS
  Automated Kaggle 16 GB GPU launcher, status monitor, and result puller for NeuroStroke AI.

.DESCRIPTION
  Requires a Kaggle API token saved at:
    $HOME\.kaggle\kaggle.json
  (Download in 10 seconds from https://www.kaggle.com/settings -> API -> Create New Token.)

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
$kaggleJson = Join-Path $HOME '.kaggle\kaggle.json'

if (-not (Test-Path -LiteralPath $kaggleJson)) {
    throw @"
Kaggle API token not found at: $kaggleJson
Get it in 10 seconds:
  1. Open https://www.kaggle.com/settings
  2. Scroll to 'API' -> click 'Create New Token' (downloads kaggle.json)
  3. Move kaggle.json to: $kaggleJson
  4. Re-run: .\scripts\kaggle-gpu-launch.ps1 -Action push -Target all
"@
}

$cred = Get-Content -LiteralPath $kaggleJson -Raw | ConvertFrom-Json
$username = $cred.username
if (-not $username) {
    throw "Invalid kaggle.json: missing 'username' field."
}

# Ensure kaggle CLI is available via uvx or python -m kaggle
$useUvx = $false
if (Get-Command kaggle -ErrorAction SilentlyContinue) {
    $kaggleExe = 'kaggle'
} elseif (Get-Command uvx -ErrorAction SilentlyContinue) {
    $useUvx = $true
} else {
    throw "Neither 'kaggle' nor 'uvx' was found on PATH. Install uv or run: pip install kaggle"
}

function Invoke-Kaggle {
    param([string[]]$ArgsList)
    if ($useUvx) {
        & uvx --from kaggle kaggle @ArgsList
    } else {
        & $kaggleExe @ArgsList
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Kaggle CLI command failed with exit code ${LASTEXITCODE}: $($ArgsList -join ' ')"
    }
}

$jobs = @()
if ($Target -in @('all', 'bhsd')) {
    $jobs += @{
        Name           = 'BHSD Hybrid CNN+ViT (MoE + 5-Fold CV + Multi-Label)'
        Slug           = 'neurostroke-bhsd-hybrid-gpu'
        Title          = 'NeuroStroke BHSD Hybrid CNN-ViT GPU'
        NotebookPath   = Join-Path $repoRoot 'training\bhsd\Train_BHSD_Hybrid_CNN_ViT_Research_Kaggle.ipynb'
        DatasetSources = @()
        ZipName        = 'neurostroke_bhsd_gpu_results.zip'
    }
}
if ($Target -in @('all', 'isles')) {
    $jobs += @{
        Name           = 'ISLES-2022 HybridResUNet3DViT + ResUNet3D Ablation'
        Slug           = 'neurostroke-isles2022-hybrid3d-gpu'
        Title          = 'NeuroStroke ISLES-2022 Hybrid 3D GPU'
        NotebookPath   = Join-Path $repoRoot 'training\isles2022\Train_ISLES2022_Hybrid3D_Research_Kaggle.ipynb'
        DatasetSources = @('orvile/isles-2022-brain-stoke-dataset')
        ZipName        = 'neurostroke_isles_gpu_results.zip'
    }
}

$stagingRoot = Join-Path $repoRoot 'data\kaggle_runs'
New-Item -ItemType Directory -Force -Path $stagingRoot | Out-Null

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
            id              = $kernelId
            title           = $job.Title
            code_file       = $nbFile
            language        = 'python'
            kernel_type     = 'notebook'
            is_private      = $true
            enable_gpu      = $true
            enable_tpu      = $false
            enable_internet = $true
            dataset_sources = $job.DatasetSources
            competition_sources = @()
            kernel_sources  = @()
            model_sources   = @()
        }
        $metaPath = Join-Path $stageDir 'kernel-metadata.json'
        $meta | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $metaPath -Encoding UTF8

        Invoke-Kaggle -ArgsList @('kernels', 'push', '-p', $stageDir)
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
    $bhsdZip = Join-Path $stagingRoot 'neurostroke-bhsd-hybrid-gpu_output\neurostroke_bhsd_gpu_results.zip'
    $islesZip = Join-Path $stagingRoot 'neurostroke-isles2022-hybrid3d-gpu_output\neurostroke_isles_gpu_results.zip'
    $importArgs = @{}
    if (Test-Path -LiteralPath $bhsdZip) { $importArgs['BhsdZip'] = $bhsdZip }
    if (Test-Path -LiteralPath $islesZip) { $importArgs['IslesZip'] = $islesZip }
    if ($importArgs.Count -gt 0) {
        Write-Host "`nImporting verified GPU results into data/models/..."
        & (Join-Path $PSScriptRoot 'import-kaggle-results.ps1') @importArgs
    }
}
