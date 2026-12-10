$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$serviceDir = Join-Path $repoRoot 'services/model-service'

# Auto-select preferred 3D MRI weights (HybridResUNet3DViT first, then ResUNet3D fallback)
$mriCandidates = @(
    (Join-Path $repoRoot 'data/models/isles2022_hybrid_resunet3d_vit.pt'),
    (Join-Path $repoRoot 'data/models/isles2022_resunet3d.pt')
)
$weights = $mriCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if ($weights) {
    $env:MODEL_WEIGHTS_PATH = $weights
}

# Auto-select preferred 2D/2.5D CT Hybrid CNN+ViT weights (MoE multi-label first, then single-class)
$ctCandidates = @(
    (Join-Path $repoRoot 'data/models/bhsd_hybrid/bhsd_hybrid_moe_guided_multilabel_full.pt'),
    (Join-Path $repoRoot 'data/models/bhsd_hybrid/bhsd_hybrid_moe_guided_single_class.pt'),
    (Join-Path $repoRoot 'data/models/bhsd_hybrid/bhsd_hybrid_concat_single_class.pt')
)
$ctWeights = $ctCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if ($ctWeights) {
    $env:CT_MODEL_WEIGHTS_PATH = $ctWeights
}

if (-not $weights -and -not $ctWeights) {
    throw "No model weights found under data/models/. Run scripts/train-plan-a-research.ps1 or download weights from Kaggle first."
}

if (-not $env:MODEL_MC_PASSES) { $env:MODEL_MC_PASSES = '2' }
Write-Host "Starting NeuroStroke Model Inference Service on http://127.0.0.1:8100"
if ($weights)   { Write-Host "  MRI 3D weights : $weights" }
if ($ctWeights) { Write-Host "  CT Hybrid CNN+ViT weights: $ctWeights" }

Push-Location $serviceDir
try {
    uv run uvicorn model_service.server:app --host 127.0.0.1 --port 8100
} finally {
    Pop-Location
}
