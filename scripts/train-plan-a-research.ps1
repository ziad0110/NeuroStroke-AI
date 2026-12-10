<#
.SYNOPSIS
One-click local training runner for NeuroStroke AI — Plan A + Research Track C.
Run from normal Windows PowerShell to utilize NVIDIA Quadro T1000 (4 GB VRAM) or CPU.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts/train-plan-a-research.ps1 -Track bhsd-ablation
powershell -ExecutionPolicy Bypass -File scripts/train-plan-a-research.ps1 -Track bhsd-multilabel
powershell -ExecutionPolicy Bypass -File scripts/train-plan-a-research.ps1 -Track bhsd-cv5
powershell -ExecutionPolicy Bypass -File scripts/train-plan-a-research.ps1 -Track isles-hybrid
powershell -ExecutionPolicy Bypass -File scripts/train-plan-a-research.ps1 -Track all
#>
param(
    [ValidateSet('bhsd-ablation', 'bhsd-multilabel', 'bhsd-cv5', 'isles-hybrid', 'isles-baseline', 'all')]
    [string]$Track = 'bhsd-ablation',
    [int]$BhsdEpochs = 25,
    [int]$IslesEpochs = 80
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

Write-Host "=== NeuroStroke AI — Plan A + Research Track C Local Trainer ==="
uv run --project services/model-service python -c "import torch; print('PyTorch:', torch.__version__, '| CUDA:', torch.cuda.is_available(), '| GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"

function Run-BhsdAblation {
    Write-Host "`n[1/4] Training BHSD 4-Model Ablation (CNN vs ViT vs Hybrid Concat vs Hybrid MoE+Mask-Guided)..."
    uv run --project services/model-service python -u training/bhsd/train_bhsd_hybrid.py `
        --mode ablation --task single_class --input-mode 3window `
        --cnn-backbone convnext_tiny --vit-backbone swin_tiny_patch4_window7_224 `
        --epochs $BhsdEpochs --batch-size 8 --grad-accum 2 --lr 3e-4 `
        --output-dir data/models/bhsd_hybrid
}

function Run-BhsdMultiLabel {
    Write-Host "`n[2/4] Training BHSD Full Multi-Label + Normal (6,268 slices) Hybrid MoE Model..."
    uv run --project services/model-service python -u training/bhsd/train_bhsd_hybrid.py `
        --mode holdout --arch hybrid_moe_guided --task multilabel_full --input-mode 3window `
        --cnn-backbone convnext_tiny --vit-backbone swin_tiny_patch4_window7_224 `
        --epochs $BhsdEpochs --batch-size 8 --grad-accum 2 --lr 3e-4 `
        --output-dir data/models/bhsd_hybrid
}

function Run-BhsdCv5 {
    Write-Host "`n[3/4] Running Research Track C: 5-Fold Stratified Patient-Prefix CV (BHSD)..."
    uv run --project services/model-service python -u training/bhsd/train_bhsd_hybrid.py `
        --mode cv5 --arch hybrid_moe_guided --task single_class --input-mode 3window `
        --cnn-backbone convnext_tiny --vit-backbone swin_tiny_patch4_window7_224 `
        --epochs $BhsdEpochs --batch-size 8 --grad-accum 2 --lr 3e-4 `
        --output-dir data/models/bhsd_hybrid
}

function Run-IslesHybrid {
    Write-Host "`n[4/4] Training ISLES-2022 HybridResUNet3DViT + Held-Out 50-Patient Evaluation..."
    uv run --project services/model-service python -u training/isles2022/train.py `
        --arch HybridResUNet3DViT --sequences DWI ADC --loss focal_tversky `
        --epochs $IslesEpochs --base-channels 24 --batch-size 2 --patches-per-subject 4 `
        --output data/models/isles2022_hybrid_resunet3d_vit.pt
    uv run --project services/model-service python -u training/isles2022/evaluate.py `
        --weights data/models/isles2022_hybrid_resunet3d_vit.pt --split test --mc-passes 4 `
        --output data/models/isles2022_hybrid_resunet3d_vit_test_eval.json
}

function Run-IslesBaseline {
    Write-Host "`nTraining ISLES-2022 Baseline ResUNet3D + Held-Out 50-Patient Evaluation..."
    uv run --project services/model-service python -u training/isles2022/train.py `
        --arch ResUNet3D --sequences DWI ADC --loss dice_bce `
        --epochs $IslesEpochs --base-channels 24 --batch-size 2 --patches-per-subject 4 `
        --output data/models/isles2022_resunet3d.pt
    uv run --project services/model-service python -u training/isles2022/evaluate.py `
        --weights data/models/isles2022_resunet3d.pt --split test --mc-passes 4 `
        --output data/models/isles2022_resunet3d_test_eval.json
}

switch ($Track) {
    'bhsd-ablation'   { Run-BhsdAblation }
    'bhsd-multilabel' { Run-BhsdMultiLabel }
    'bhsd-cv5'        { Run-BhsdCv5 }
    'isles-hybrid'    { Run-IslesHybrid }
    'isles-baseline'  { Run-IslesBaseline }
    'all' {
        Run-BhsdAblation
        Run-BhsdMultiLabel
        Run-BhsdCv5
        Run-IslesBaseline
        Run-IslesHybrid
        uv run --project services/model-service python training/isles2022/compare_models_wilcoxon.py `
            --baseline data/models/isles2022_resunet3d_test_eval.json `
            --proposed data/models/isles2022_hybrid_resunet3d_vit_test_eval.json `
            --output-json data/models/isles2022_wilcoxon_comparison.json `
            --output-md data/models/isles2022_wilcoxon_comparison.md
    }
}
Write-Host "`nDone! All checkpoints, metrics, and figures are saved under data/models/."
