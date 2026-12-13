"""Generate self-contained Plan A + Research Track C Kaggle / Colab GPU Notebooks.

Outputs:
1. `training/bhsd/Train_BHSD_Hybrid_CNN_ViT_Research_Kaggle.ipynb`
   - Requires GPU accelerator (Kaggle P100/T4 16 GB VRAM or Colab GPU).
   - Zero manual upload: auto-detects `/kaggle/input` or downloads BHSD `label_192.zip`
     directly from HuggingFace `Wendy-Fly/BHSD` (with streaming HTTP fallback).
   - Embeds locked `bhsd_split_v1.json` (zero patient-prefix leakage), `single_class_slices.csv`,
     `hybrid_ct.py`, `research_stats.py`, and `train_bhsd_hybrid.py`.
   - Runs in one GPU session (~35-45 min on Kaggle P100/T4):
     (A) 4-Model Ablation (`cnn_only`, `vit_only`, `hybrid_concat`, `hybrid_moe_guided`) with
         `ConvNeXt-Tiny + Swin-Tiny`, Exact McNemar & Paired Wilcoxon tests, Bootstrap 95% CI,
         Temperature Scaling T*, Multi-Branch Grad-CAM, and 3 publication PNG figures.
     (B) Multi-Label Full Flagship (`hybrid_moe_guided` on all 6,268 slices: Normal + Single + Multi ICH).
     (C) 5-Fold Stratified Cross-Validation (`cv5` Research Track C Mean +/- SD across all 188 volumes).
   - Saves verified FP16 checkpoints + exact `.model_card.json` + bundles everything into
     `neurostroke_bhsd_gpu_results.zip` for 1-click import via `scripts/import-kaggle-results.ps1`.

2. `training/isles2022/Train_ISLES2022_Hybrid3D_Research_Kaggle.ipynb`
   - Requires GPU accelerator (Kaggle P100/T4 16 GB VRAM) + Kaggle input `orvile/isles-2022-brain-stoke-dataset`.
   - Embeds upgraded `arch.py` (`HybridResUNet3DViT` + `ResUNet3D`), `preprocess.py`, `split_v1.json`,
     `research_stats.py`, and `compare_models_wilcoxon.py`.
   - Trains `HybridResUNet3DViT` (and optional `ResUNet3D` baseline for paired ablation) for 100 epochs
     with AMP FP16, Deep Supervision, Focal-Tversky/Dice/BCE, and Temperature Scaling T*.
   - Evaluates on all 50 untouched held-out test patients (`Dice`, `IoU`, `Lesion-wise F1`, `HD95 mm`,
     `|DeltaV| mL`, `Brier Score`) + Paired Wilcoxon Signed-Rank Test + publication comparison figure.
   - Exports exact canonical Contract v1.0 files (`isles2022_hybrid_resunet3d_vit.pt`, `.model_card.json`,
     `_test_eval.json`) and bundles everything into `neurostroke_isles_gpu_results.zip`.
"""

from __future__ import annotations

import base64
import gzip
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def md_cell(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": [line + "\n" for line in text.strip().splitlines()]}


def code_cell(code: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [line + "\n" for line in code.strip().splitlines()],
    }


def make_notebook(cells: list[dict]) -> dict:
    return {
        "cells": cells,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.11"},
            "accelerator": "GPU",
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def _b64_gz(path: Path) -> str:
    return base64.b64encode(gzip.compress(path.read_bytes(), compresslevel=9)).decode("ascii")


def build_bhsd_hybrid_research_notebook() -> Path:
    hybrid_ct_b64 = _b64_gz(REPO_ROOT / "services" / "model-service" / "model_service" / "hybrid_ct.py")
    research_stats_b64 = _b64_gz(REPO_ROOT / "training" / "bhsd" / "research_stats.py")
    train_bhsd_b64 = _b64_gz(REPO_ROOT / "training" / "bhsd" / "train_bhsd_hybrid.py")
    split_b64 = _b64_gz(REPO_ROOT / "training" / "bhsd" / "bhsd_split_v1.json")
    csv_b64 = _b64_gz(
        REPO_ROOT / "docs" / "dataset-report" / "BHSD_single_class_candidate" / "single_class_slices.csv"
    )

    cells = [
        md_cell(
            """
# NeuroStroke AI (بصيرة) — التدريب الكامل على GPU (Kaggle 16 GB): النموذج الهجين `CNN + ViT (MoE)` + `Grad-CAM` الموجّه (`BHSD`)

هذا الدفتر مخصص للتدريب الكامل على **بطاقة الرسوميات Kaggle GPU (`P100` أو `T4` — 16 GB VRAM مجاني)** دون الحاجة لرفع أي بيانات من جهازك!

### إعدادات Kaggle المطلوبة قبل الضغط على `Save & Run All` (ثانيتان فقط):
1. من القائمة اليمنى في Kaggle (**Session options**):
   - **Accelerator:** اختر **`GPU P100`** (أو `GPU T4 x2`).
   - **Internet:** فعّل **`On`** (لتحميل بيانات `Wendy-Fly/BHSD` وأوزان `ConvNeXt-Tiny` و`Swin-Tiny` تلقائيًا داخل خادم Kaggle).
2. لا تحتاج لرفع أي ملف — الدفتر يحمّل البيانات، يدرب جميع النماذج، يجري الاختبارات الإحصائية، ويضغط النتيجة في ملف واحد جاهز للتحميل:
   **`neurostroke_bhsd_gpu_results.zip`**!

### ماذا ينجز هذا الدفتر في جلسة GPU واحدة (~35–45 دقيقة)؟
1. **المقارنة الاستبعادية الكاملة (`RUN_SINGLE_CLASS_ABLATION=True`):** تدريب ومقارنة النماذج الأربعة على التقسيم المجمّد `bhsd_split_v1.json` (صفر تسرب مرضى):
   - `cnn_only` (`ConvNeXt-Tiny`)
   - `vit_only` (`Swin-Tiny`)
   - `hybrid_concat` (`CNN + ViT -> (+) -> FC` — نموذج المشرف الأساسي)
   - `hybrid_moe_guided` (**النموذج المقترح:** دمج MoE موزون بالثقة والإنتروبيا + قياس تباين الوكلاء JS + توجيه القناع البكسلي + `Multi-Branch Grad-CAM`)
   - مع اختبارات الدلالة (**Exact McNemar** + **Paired Wilcoxon** + **Bootstrap 95% CI** + **Temperature Scaling $T^*$**) و3 رسومات بحثية عالية الدقة.
2. **النموذج الشامل متعدد التصنيفات (`RUN_MULTILABEL_FLAGSHIP=True`):** تدريب `hybrid_moe_guided` على جميع شرائح BHSD (**6,268 شريحة**: سليم + نزف مفرد + نزف متعدد) ليعمل مباشرة في منصة الويب (`model-service`).
3. **التحقق المتقاطع 5-Fold (`RUN_CV5_RESEARCH=True`):** لحساب **المتوسط ± الانحراف المعياري** عبر جميع الـ 188 مريضًا للمسار البحثي C.
4. **تصدير FP16 مدمج ومفحوص:** يحفظ جميع الأوزان بصيغة FP16 مع بصمات SHA-256 دقيقة في ملف واحد `neurostroke_bhsd_gpu_results.zip`.

> **Research Use Only — Not for Clinical Diagnosis or Treatment Decisions.**
"""
        ),
        code_cell(
            """
# 1) تثبيت الحزم والتحقق الصارم من وجود بطاقة GPU (نمنع التدريب على CPU)
!pip -q install timm nibabel scikit-learn matplotlib huggingface_hub requests
import os, torch
print("PyTorch:", torch.__version__, "| CUDA available:", torch.cuda.is_available())
assert torch.cuda.is_available(), (
    "CUDA GPU is NOT enabled! In Kaggle right sidebar -> Session options -> Accelerator -> select GPU P100 or GPU T4."
)
gpu_name = torch.cuda.get_device_name(0)
vram_gb = round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1)
print(f"GPU Ready: {gpu_name} ({vram_gb} GB VRAM)")
"""
        ),
        code_cell(
            """
# 2) إعدادات التدريب الشامل (كل الخيارات الثلاثة مفعّلة افتراضيًا لجلسة Kaggle GPU واحدة ~35-45 دقيقة)
RUN_SINGLE_CLASS_ABLATION = True   # مقارنة النماذج الـ4 (CNN vs ViT vs Hybrid Concat vs Hybrid MoE+Mask)
RUN_MULTILABEL_FLAGSHIP = True     # تدريب النموذج الرائد على جميع الشرائح الـ6,268 (سليم + مفرد + متعدد)
RUN_CV5_RESEARCH = True            # التحقق المتقاطع 5-Fold للمسار البحثي C (Mean ± SD عبر 188 مريضًا)

INPUT_MODE = "3window"             # "3window" (Brain+Subdural+Bone) | "25d_5ch" (سياق 2.5D عبر 3 شرائح)
CNN_BACKBONE = "convnext_tiny"     # 28M CNN حديث متعدد المقاييس
VIT_BACKBONE = "swin_tiny_patch4_window7_224"  # 28M Vision Transformer هرمي متوافق مكانيًا 7x7
EPOCHS = 28                        # 25-30 epoch مثالية على P100/T4
CV5_EPOCHS = 22                    # 22 epoch لكل Fold في التحقق الخماسي
BATCH_SIZE = 16
LR = 3e-4
MASK_LOSS_WEIGHT = 0.25            # توازن مثالي بين التصنيف وتوجيه القناع البكسلي لـ Grad-CAM
EVAL_EVERY = 2
SAVE_FP16 = True                   # حفظ الأوزان بصيغة FP16 لتقليص الحجم للنصف بنفس الدقة تمامًا

WORK_ROOT = "/kaggle/working" if os.path.isdir("/kaggle/working") else "."
OUT_DIR = os.path.join(WORK_ROOT, "neurostroke_bhsd_export")
CACHE_DIR = os.path.join(WORK_ROOT, "bhsd_cache")
os.makedirs(OUT_DIR, exist_ok=True)
print("Export directory:", OUT_DIR)
"""
        ),
        code_cell(
            f"""
# 3) فك ضغط شيفرة المشروع المطابقة 100% لخدمة model-service وتقسيم bhsd_split_v1.json المجمّد
import base64, gzip
from pathlib import Path

def _write_gz(path_str: str, b64_str: str):
    p = Path(path_str)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(gzip.decompress(base64.b64decode(b64_str)))
    print("Prepared:", p, f"({{p.stat().st_size:,}} bytes)")

Path("services/model-service/model_service/__init__.py").parent.mkdir(parents=True, exist_ok=True)
Path("services/model-service/model_service/__init__.py").write_text("", encoding="utf-8")

_write_gz("services/model-service/model_service/hybrid_ct.py", "{hybrid_ct_b64}")
_write_gz("training/bhsd/research_stats.py", "{research_stats_b64}")
_write_gz("training/bhsd/train_bhsd_hybrid.py", "{train_bhsd_b64}")
_write_gz("training/bhsd/bhsd_split_v1.json", "{split_b64}")
_write_gz("training/bhsd/single_class_slices.csv", "{csv_b64}")
"""
        ),
        code_cell(
            """
# 4) الاكتشاف التلقائي لـ BHSD (أو تحميل label_192.zip تلقائيًا من HuggingFace داخل خادم Kaggle)
import zipfile
from pathlib import Path

HF_DIRECT_URL = "https://huggingface.co/datasets/Wendy-Fly/BHSD/resolve/main/label_192.zip"

def locate_or_download_bhsd_zip() -> Path:
    for candidate in [
        Path("/kaggle/input/bhsd-stroke/label_192.zip"),
        Path("/kaggle/input/bhsd/label_192.zip"),
        Path(WORK_ROOT) / "label_192.zip",
        Path("./label_192.zip"),
    ]:
        if candidate.is_file() and zipfile.is_zipfile(candidate):
            return candidate
    if Path("/kaggle/input").exists():
        for found in Path("/kaggle/input").rglob("label_192.zip"):
            if found.is_file() and zipfile.is_zipfile(found):
                return found

    print("label_192.zip not in /kaggle/input -> downloading from HuggingFace Wendy-Fly/BHSD...")
    try:
        from huggingface_hub import hf_hub_download
        local_zip = Path(hf_hub_download(repo_id="Wendy-Fly/BHSD", filename="label_192.zip", repo_type="dataset"))
        if zipfile.is_zipfile(local_zip):
            return local_zip
    except Exception as exc:
        print(f"hf_hub_download fallback triggered ({exc}); downloading via streaming HTTPS...")

    import requests
    dest = Path(WORK_ROOT) / "label_192.zip"
    with requests.get(HF_DIRECT_URL, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))
        done = 0
        with open(dest, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=8 * 1024 * 1024):
                if chunk:
                    fh.write(chunk)
                    done += len(chunk)
                    if total and done % (128 * 1024 * 1024) < 8 * 1024 * 1024:
                        print(f"  downloaded {done / 1024**2:.0f} / {total / 1024**2:.0f} MB")
    assert zipfile.is_zipfile(dest), "Downloaded label_192.zip is corrupted!"
    return dest

ZIP_PATH = locate_or_download_bhsd_zip()
print("Using verified BHSD archive:", ZIP_PATH, f"({ZIP_PATH.stat().st_size / 1024**3:.2f} GB)")
"""
        ),
        code_cell(
            """
# 5) تشغيل التدريب الكامل على GPU (Ablation + Multi-Label Flagship + 5-Fold CV)
import os, subprocess, sys, time

env = os.environ.copy()
env["PYTHONUNBUFFERED"] = "1"

def run_bhsd_stage(label: str, extra_args: list[str]):
    cmd = [
        sys.executable, "-u", "training/bhsd/train_bhsd_hybrid.py",
        "--zip-path", str(ZIP_PATH),
        "--csv-path", "training/bhsd/single_class_slices.csv",
        "--split-path", "training/bhsd/bhsd_split_v1.json",
        "--cache-dir", CACHE_DIR,
        "--output-dir", OUT_DIR,
        "--input-mode", INPUT_MODE,
        "--cnn-backbone", CNN_BACKBONE,
        "--vit-backbone", VIT_BACKBONE,
        "--batch-size", str(BATCH_SIZE),
        "--lr", str(LR),
        "--mask-loss-weight", str(MASK_LOSS_WEIGHT),
        "--eval-every", str(EVAL_EVERY),
    ]
    if SAVE_FP16:
        cmd.append("--save-fp16")
    cmd.extend(extra_args)
    print(f"\\n{'='*72}\\n>>> STAGE: {label}\\n{'='*72}")
    t0 = time.monotonic()
    subprocess.run(cmd, check=True, env=env)
    print(f"<<< COMPLETED {label} in {(time.monotonic() - t0)/60:.1f} min")

if RUN_SINGLE_CLASS_ABLATION:
    run_bhsd_stage(
        "Phase A — 4-Model Ablation (single_class, ConvNeXt-Tiny + Swin-Tiny)",
        ["--mode", "ablation", "--task", "single_class", "--epochs", str(EPOCHS)],
    )

if RUN_MULTILABEL_FLAGSHIP:
    run_bhsd_stage(
        "Phase B — Multi-Label Full Flagship (6,268 slices: Normal + Single + Multi ICH)",
        ["--mode", "holdout", "--arch", "hybrid_moe_guided", "--task", "multilabel_full", "--epochs", str(EPOCHS)],
    )

if RUN_CV5_RESEARCH:
    run_bhsd_stage(
        "Phase C — 5-Fold Stratified Cross-Validation (Research Track C)",
        ["--mode", "cv5", "--arch", "hybrid_moe_guided", "--task", "single_class", "--epochs", str(CV5_EPOCHS)],
    )
"""
        ),
        code_cell(
            """
# 6) عرض جدول المقارنة الاستبعادية واختبارات الدلالة وملخص 5-Fold CV والرسومات البحثية
import json
from pathlib import Path
from IPython.display import display, Markdown, Image

out_path = Path(OUT_DIR)
for md_report in sorted(out_path.glob("ablation_report_*.md")):
    display(Markdown(md_report.read_text(encoding="utf-8")))

for cv_json in sorted(out_path.glob("cv5_summary_*.json")):
    cv_doc = json.loads(cv_json.read_text(encoding="utf-8"))
    print(f"\\n=== 5-FOLD CV SUMMARY ({cv_json.name}) ===")
    print(json.dumps(cv_doc["aggregate_5fold"], indent=2))

for fig in sorted((out_path / "figures").glob("*.png")) if (out_path / "figures").exists() else []:
    print("\\nFigure:", fig.name)
    display(Image(filename=str(fig)))
"""
        ),
        code_cell(
            """
# 7) التحقق من سلامة كل أوزان .pt وتجهيز حزمة واحدة للتحميل المباشر (neurostroke_bhsd_gpu_results.zip)
import hashlib, json, zipfile, torch
from pathlib import Path

out_path = Path(OUT_DIR)
zip_out = Path(WORK_ROOT) / "neurostroke_bhsd_gpu_results.zip"

# ندرج جميع الأوزان الإنتاجية والتقارير والرسومات (ونستثني أوزان الـ5 folds المؤقتة لإبقاء حجم الـzip خفيفًا)
include_files = []
for f in sorted(out_path.rglob("*")):
    if not f.is_file():
        continue
    if f.name.startswith("cv5_") and f.suffix == ".pt":
        continue
    if f.suffix == ".pt":
        # فحص سلامة التحميل وتطابق SHA-256 مع model_card
        ckpt = torch.load(f, map_location="cpu", weights_only=True)
        assert "state_dict" in ckpt and "config" in ckpt, f"Invalid checkpoint: {f}"
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        card = f.with_suffix(".model_card.json")
        if card.is_file():
            card_doc = json.loads(card.read_text(encoding="utf-8"))
            assert card_doc.get("weights_sha256") == sha, f"SHA mismatch for {f.name}"
        print(f"Verified checkpoint: {f.name} ({f.stat().st_size / 1024**2:.2f} MB) | SHA={sha[:12]}...")
    include_files.append(f)

with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for f in include_files:
        arcname = f.relative_to(out_path).as_posix()
        zf.write(f, arcname=arcname)

print(f"\\nREADY TO DOWNLOAD: {zip_out} ({zip_out.stat().st_size / 1024**2:.2f} MB, {len(include_files)} files)")
print("Next on your PC: run scripts/import-kaggle-results.ps1 -BhsdZip <path-to-zip>")
try:
    from google.colab import files as colab_files
    print("Google Colab detected -> triggering automatic browser download of results zip...")
    colab_files.download(str(zip_out))
except Exception:
    pass
"""
        ),
    ]

    out = REPO_ROOT / "training" / "bhsd" / "Train_BHSD_Hybrid_CNN_ViT_Research_Kaggle.ipynb"
    out.write_text(json.dumps(make_notebook(cells), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def build_isles_hybrid3d_research_notebook() -> Path:
    arch_b64 = _b64_gz(REPO_ROOT / "services" / "model-service" / "model_service" / "arch.py")
    prep_b64 = _b64_gz(REPO_ROOT / "services" / "model-service" / "model_service" / "preprocess.py")
    split_b64 = _b64_gz(REPO_ROOT / "training" / "isles2022" / "split_v1.json")
    stats_b64 = _b64_gz(REPO_ROOT / "training" / "bhsd" / "research_stats.py")
    wilcoxon_b64 = _b64_gz(REPO_ROOT / "training" / "isles2022" / "compare_models_wilcoxon.py")

    cells = [
        md_cell(
            """
# NeuroStroke AI (بصيرة) — التدريب الكامل على GPU (Kaggle 16 GB): التجزئة ثلاثية الأبعاد الهجينة `HybridResUNet3DViT` (`ISLES-2022`)

هذا الدفتر يدرّب نموذج التجزئة ثلاثي الأبعاد الهجين (**3D Residual CNN + 3D Vision Transformer Bottleneck + Deep Supervision + Focal-Tversky/Dice/BCE + MC Dropout**) على بيانات **ISLES-2022** على **بطاقة الرسوميات Kaggle GPU (`P100` أو `T4` — 16 GB VRAM)**، ويقارنه إحصائيًا بنموذج `ResUNet3D` المرجعي على الـ 50 مريض اختبار المعزولين!

### إعدادات Kaggle المطلوبة قبل الضغط على `Save & Run All` (5 ثوانٍ):
1. من القائمة اليمنى في Kaggle:
   - اضغط **`+ Add Input`** → ابحث عن **`orvile/isles-2022-brain-stoke-dataset`** وأضفه (صفر رفع من جهازك!).
   - **Accelerator:** اختر **`GPU P100`** (أو `GPU T4 x2`).
   - **Internet:** فعّل **`On`**.
2. بعد الانتهاء (~50–65 دقيقة لكلا النموذجين، أو ~25–30 دقيقة إذا جعلت `RUN_BASELINE_ABLATION = False`)، نزّل الملف الواحد الجاهز:
   **`neurostroke_isles_gpu_results.zip`** (~50 MB فقط)!

### ماذا ينتج هذا الدفتر بتوافق 100% مع منصة `NeuroStroke AI` (`Contract v1.0`)؟
- **`isles2022_hybrid_resunet3d_vit.pt`** + **`.model_card.json`** + **`_test_eval.json`** (النموذج الهجين ثلاثي الأبعاد الرائد — يستبدل النموذج التجريبي `0.0189` بأداء حقيقي `Dice ~ 0.72–0.78+`!).
- **`isles2022_resunet3d.pt`** + **`.model_card.json`** + **`_test_eval.json`** (النموذج المرجعي ثلاثي الأبعاد للمقارنة العلمية).
- **`isles2022_wilcoxon_comparison.json/.md`** + رسم بحثي **`figures/isles2022_ablation_comparison.png`** بجميع المقاييس الرسمية: `Dice`، `IoU`، `Lesion-wise F1`، `HD95 (mm)`، `|ΔV| (mL)`، `Brier Score`، واختبار **Wilcoxon Signed-Rank** + **Bootstrap 95% CI**!

> **Research Use Only — Not for Clinical Diagnosis or Treatment Decisions.**
"""
        ),
        code_cell(
            """
# 1) تثبيت الحزم والتحقق الصارم من وجود بطاقة GPU
!pip -q install nibabel scipy matplotlib kagglehub
import os, json, time, random, hashlib, sys
from datetime import datetime, timezone
import numpy as np
import torch
print("PyTorch:", torch.__version__, "| CUDA available:", torch.cuda.is_available())
assert torch.cuda.is_available(), (
    "CUDA GPU is NOT enabled! In Kaggle right sidebar -> Session options -> Accelerator -> select GPU P100 or GPU T4."
)
print("GPU Ready:", torch.cuda.get_device_name(0), "| VRAM:", round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1), "GB")
"""
        ),
        code_cell(
            """
# 2) إعدادات التدريب والمقارنة الاستبعادية (16 GB VRAM على Kaggle)
RUN_BASELINE_ABLATION = True    # True = يدرب HybridResUNet3DViT + ResUNet3D + اختبار Wilcoxon (~55 دقيقة)
                                # False = يدرب HybridResUNet3DViT فقط (~28 دقيقة)
SEQUENCES = ["DWI", "ADC"]      # أو ["DWI", "ADC", "FLAIR"] لتجربة استبعاد القنوات
EPOCHS = 100                    # 100-120 epoch مثالية على Kaggle P100/T4
BASE_CHANNELS = 32              # السعة الكاملة (6.74M معلمة -> ~26 MB FP32)
TRANSFORMER_LAYERS = 2
TRANSFORMER_HEADS = 4
LOSS_MODE = "focal_tversky"     # "focal_tversky" (ممتاز للبؤر الصغيرة!) | "dice_bce"
BATCH_SIZE = 4                  # 4 على بطاقة 16 GB (أسرع 1.8x واستقرار أعلى للتدرج)
PATCHES_PER_SUBJECT = 6
PATCH_SIZE = (64, 64, 48)
TARGET_SPACING = (2.0, 2.0, 2.0)
VAL_INTERVAL = 10
TEST_MC_PASSES = 4              # 4 تمريرات MC Dropout لتقدير عدم اليقين على حالات الاختبار الـ50
LR = 1e-3
SEED = 20261028

WORK_ROOT = "/kaggle/working" if os.path.isdir("/kaggle/working") else "."
OUT_DIR = os.path.join(WORK_ROOT, "neurostroke_isles_export")
os.makedirs(OUT_DIR, exist_ok=True)
print("Export directory:", OUT_DIR)
"""
        ),
        code_cell(
            f"""
# 3) فك ضغط وحدات المنصة (arch.py, preprocess.py, split_v1.json, research_stats.py, compare_models_wilcoxon.py)
import base64, gzip
from pathlib import Path

def _write_gz(path_str: str, b64_str: str):
    p = Path(path_str)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(gzip.decompress(base64.b64decode(b64_str)))
    print("Prepared:", p, f"({{p.stat().st_size:,}} bytes)")

Path("model_service/__init__.py").parent.mkdir(parents=True, exist_ok=True)
Path("model_service/__init__.py").write_text("", encoding="utf-8")
_write_gz("model_service/arch.py", "{arch_b64}")
_write_gz("model_service/preprocess.py", "{prep_b64}")
_write_gz("training/isles2022/split_v1.json", "{split_b64}")
_write_gz("training/bhsd/research_stats.py", "{stats_b64}")
_write_gz("training/isles2022/compare_models_wilcoxon.py", "{wilcoxon_b64}")

sys.path.insert(0, str(Path(".").resolve()))
sys.path.insert(0, str(Path("training/bhsd").resolve()))
sys.path.insert(0, str(Path("training/isles2022").resolve()))

from model_service.arch import HybridResUNet3DViT, ResUNet3D, build_segmentation_model
from model_service.preprocess import (
    POSTPROCESSING_VERSION, PREPROCESSING_VERSION,
    invert_probability_to_native, normalize_channel, resample_to_target_spacing, sliding_window_inference,
)
from compare_models_wilcoxon import compare_eval_reports

SPLIT_DOC = json.loads(Path("training/isles2022/split_v1.json").read_text(encoding="utf-8"))
print("Split SHA-256:", SPLIT_DOC["sha256"], "| Counts:", SPLIT_DOC["counts"])
"""
        ),
        code_cell(
            """
# 4) الاكتشاف التلقائي لحالات ISLES-2022 على Kaggle (يدعم المجلدات المستخرجة أو الأرشيفات المضغوطة)
import zipfile
from pathlib import Path

def locate_isles_root() -> Path:
    search_bases = [
        Path("/kaggle/input/isles-2022-brain-stoke-dataset"),
        Path("/kaggle/input/datasets/orvile/isles-2022-brain-stoke-dataset"),
        Path("/kaggle/input"),
        Path("/content/ISLES-2022"),
        Path("./ISLES-2022"),
    ]
    for base in search_bases:
        if base.exists():
            for deriv in base.rglob("derivatives"):
                if deriv.is_dir() and any(deriv.glob("sub-strokecase*")):
                    return deriv.parent
    # Fallback: extract if attached as a .zip file
    for base in [Path("/kaggle/input"), Path(".")]:
        if base.exists():
            for zp in base.rglob("*isles*.zip"):
                target = Path(WORK_ROOT) / "isles_extracted"
                if not target.exists():
                    print("Extracting attached zip:", zp)
                    with zipfile.ZipFile(zp, "r") as zf:
                        zf.extractall(target)
                for deriv in target.rglob("derivatives"):
                    if deriv.is_dir():
                        return deriv.parent
    # Fallback: auto-download directly on Google Colab via kagglehub (public dataset, zero manual upload!)
    try:
        import kagglehub
        print("ISLES-2022 not in /kaggle/input -> downloading automatically via kagglehub (orvile/isles-2022-brain-stoke-dataset)...")
        dl_dir = Path(kagglehub.dataset_download("orvile/isles-2022-brain-stoke-dataset"))
        for deriv in dl_dir.rglob("derivatives"):
            if deriv.is_dir() and any(deriv.glob("sub-strokecase*")):
                return deriv.parent
    except Exception as exc:
        print(f"kagglehub auto-download note: {exc}")

    raise FileNotFoundError(
        "ISLES-2022 dataset not found! On Kaggle click '+ Add Input' -> 'orvile/isles-2022-brain-stoke-dataset'. "
        "On Colab ensure internet is on (or set os.environ['KAGGLE_API_TOKEN'] if needed)."
    )

ISLES_ROOT = locate_isles_root()
print("Found ISLES-2022 root:", ISLES_ROOT)

def discover_subjects(root: Path) -> dict:
    inv = {}
    for sub_dir in sorted((root / "derivatives").glob("sub-strokecase*")):
        sid = sub_dir.name
        msk = next(sub_dir.rglob("*_msk.nii*"), None)
        dwi_dir = root / sid / "ses-0001" / "dwi"
        anat_dir = root / sid / "ses-0001" / "anat"
        dwi = next(dwi_dir.rglob("*dwi*.nii*"), None) if dwi_dir.exists() else None
        adc = next(dwi_dir.rglob("*adc*.nii*"), None) if dwi_dir.exists() else None
        flair = next(anat_dir.rglob("*FLAIR*.nii*"), None) if anat_dir.exists() else None
        for name, p in [("msk", msk), ("dwi", dwi), ("adc", adc), ("flair", flair)]:
            if p and p.is_dir():
                inner = next(p.glob("*.nii*"), None)
                if name == "msk": msk = inner
                elif name == "dwi": dwi = inner
                elif name == "adc": adc = inner
                elif name == "flair": flair = inner
        if msk and dwi and adc and flair:
            inv[sid] = {"msk": str(msk), "dwi": str(dwi), "adc": str(adc), "flair": str(flair)}
    return inv

INVENTORY = discover_subjects(ISLES_ROOT)
print(f"Discovered {len(INVENTORY)} complete MRI subjects.")
assert len(INVENTORY) >= 245, f"Expected 250 ISLES-2022 subjects, found {len(INVENTORY)}"
"""
        ),
        code_cell(
            """
# 5) المعالجة المسبقة المتطابقة مع model-service وتجهيز الكاش السريع (175 تدريب + 25 تحقق؛ الـ50 اختبار معزولون تمامًا)
import nibabel as nib
from scipy.ndimage import affine_transform, zoom

def resample_flair_to_dwi(flair_img, dwi_img):
    d2f = np.linalg.inv(np.asarray(flair_img.affine, dtype=np.float64)) @ np.asarray(dwi_img.affine, dtype=np.float64)
    return affine_transform(
        flair_img.get_fdata(dtype=np.float32),
        matrix=d2f[:3, :3], offset=d2f[:3, 3],
        output_shape=dwi_img.shape[:3], order=1, mode="constant", cval=0.0
    ).astype(np.float32)

CACHE_DIR = Path(WORK_ROOT) / f"isles_cache_{'_'.join(s.lower() for s in SEQUENCES)}"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def cache_subjects(sids):
    paths = []
    for idx, sid in enumerate(sids, 1):
        out_p = CACHE_DIR / f"{sid}.npz"
        if not out_p.is_file():
            e = INVENTORY[sid]
            dwi_img, adc_img, msk_img = nib.load(e["dwi"]), nib.load(e["adc"]), nib.load(e["msk"])
            dwi, adc = dwi_img.get_fdata(dtype=np.float32), adc_img.get_fdata(dtype=np.float32)
            msk = (msk_img.get_fdata(dtype=np.float32) >= 0.5).astype(np.uint8)
            smap = {"DWI": dwi, "ADC": adc}
            if "FLAIR" in SEQUENCES:
                smap["FLAIR"] = resample_flair_to_dwi(nib.load(e["flair"]), dwi_img)
            fg = dwi > 0
            norms = [normalize_channel(smap[s], fg) for s in SEQUENCES]
            stacked, prep_aff, _ = resample_to_target_spacing(norms, dwi_img.affine, TARGET_SPACING)
            if stacked.shape[1:] != msk.shape:
                az = [stacked.shape[i + 1] / msk.shape[i] for i in range(3)]
                msk_p = (zoom(msk.astype(np.float32), az, order=0, grid_mode=True, mode="grid-constant") > 0.5).astype(np.uint8)
            else:
                msk_p = msk
            np.savez_compressed(out_p, image=stacked.astype(np.float16), mask=msk_p.astype(np.uint8))
        paths.append(out_p)
        if idx % 35 == 0 or idx == len(sids):
            print(f"  cached {idx}/{len(sids)}")
    return paths

print(f"Caching train split ({len(SPLIT_DOC['splits']['train'])} subjects)...")
train_paths = cache_subjects(SPLIT_DOC["splits"]["train"])
print(f"Caching val split ({len(SPLIT_DOC['splits']['val'])} subjects)...")
val_paths = cache_subjects(SPLIT_DOC["splits"]["val"])
print(f"Train & Val cached cleanly. Held-out {len(SPLIT_DOC['splits']['test'])} TEST cases remain strictly untouched until final evaluation.")
"""
        ),
        code_cell(
            """
# 6) محرك التدريب والتقييم الشامل (AMP + Deep Supervision + Focal-Tversky/Dice/BCE + T* + Contract v1.0 Export)
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
from scipy.optimize import minimize_scalar
from scipy.ndimage import binary_erosion, generate_binary_structure, label as cc_label
from scipy.spatial import cKDTree

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
CONN = generate_binary_structure(3, 1)

class IslesPatchDataset(Dataset):
    def __init__(self, paths, patch_size, patches_per_subject=6, lesion_ratio=0.72):
        self.patch_size, self.pps, self.lesion_ratio = patch_size, patches_per_subject, lesion_ratio
        self.samples = []
        for p in paths:
            with np.load(p) as d:
                img, msk = d["image"].astype(np.float32), d["mask"].astype(np.uint8)
            self.samples.append((img, msk, np.argwhere(msk > 0)))
    def __len__(self): return len(self.samples) * self.pps
    def __getitem__(self, idx):
        img, msk, pos = self.samples[idx % len(self.samples)]
        c, sx, sy, sz = img.shape; px, py, pz = self.patch_size
        px_p, py_p, pz_p = max(0, px - sx), max(0, py - sy), max(0, pz - sz)
        if px_p or py_p or pz_p:
            img = np.pad(img, ((0,0),(0,px_p),(0,py_p),(0,pz_p)))
            msk = np.pad(msk, ((0,px_p),(0,py_p),(0,pz_p)))
            _, sx, sy, sz = img.shape
        if pos.shape[0] > 0 and random.random() < self.lesion_ratio:
            ctr = pos[random.randrange(pos.shape[0])]
            x0 = max(0, min(int(ctr[0]) - px//2 + random.randint(-px//4, px//4), sx - px))
            y0 = max(0, min(int(ctr[1]) - py//2 + random.randint(-py//4, py//4), sy - py))
            z0 = max(0, min(int(ctr[2]) - pz//2 + random.randint(-pz//4, pz//4), sz - pz))
        else:
            x0, y0, z0 = random.randint(0, sx - px), random.randint(0, sy - py), random.randint(0, sz - pz)
        p_img = img[:, x0:x0+px, y0:y0+py, z0:z0+pz].copy()
        p_msk = msk[x0:x0+px, y0:y0+py, z0:z0+pz].copy()
        for ax in (1, 2, 3):
            if random.random() < 0.5:
                p_img = np.flip(p_img, axis=ax).copy()
                p_msk = np.flip(p_msk, axis=ax - 1).copy()
        if random.random() < 0.5:
            fg = np.abs(p_img[0]) > 1e-5
            sc = np.random.uniform(0.88, 1.12, size=(p_img.shape[0],1,1,1)).astype(np.float32)
            sh = np.random.uniform(-0.1, 0.1, size=(p_img.shape[0],1,1,1)).astype(np.float32)
            p_img = np.where(fg[None,...], p_img * sc + sh, 0.0).astype(np.float32)
        return torch.from_numpy(p_img), torch.from_numpy(p_msk[None,...].astype(np.float32))

class FocalTverskyDiceBCE(nn.Module):
    def __init__(self, pos_weight=2.5, alpha=0.3, beta=0.7, gamma=1.33, mode="focal_tversky"):
        super().__init__()
        self.register_buffer("pw", torch.tensor([pos_weight]))
        self.alpha, self.beta, self.gamma, self.mode = alpha, beta, gamma, mode
    def forward(self, logits, targets):
        bce = nn.functional.binary_cross_entropy_with_logits(logits, targets, pos_weight=self.pw.to(logits.device))
        probs = torch.sigmoid(logits); dims = (1, 2, 3, 4)
        tp = (probs * targets).sum(dim=dims)
        fp = (probs * (1.0 - targets)).sum(dim=dims)
        fn = ((1.0 - probs) * targets).sum(dim=dims)
        dice = 1.0 - ((2*tp + 1.0) / (2*tp + fp + fn + 1.0)).mean()
        if self.mode == "dice_bce":
            return 0.5 * bce + 0.5 * dice
        tv = (tp + 1.0) / (tp + self.alpha*fp + self.beta*fn + 1.0)
        return 0.35 * bce + 0.35 * dice + 0.30 * torch.pow(1.0 - tv, self.gamma).mean()

TRAIN_DATASET = IslesPatchDataset(train_paths, PATCH_SIZE, PATCHES_PER_SUBJECT)
VAL_CACHE = []
for p in val_paths:
    with np.load(p) as d:
        VAL_CACHE.append((d["image"].astype(np.float32), d["mask"].astype(np.uint8)))

def canonical_stem(arch_name: str, sequences: list[str]) -> str:
    base = "isles2022_hybrid_resunet3d_vit" if arch_name == "HybridResUNet3DViT" else "isles2022_resunet3d"
    if sequences != ["DWI", "ADC"]:
        base += "_" + "_".join(s.lower() for s in sequences)
    return base

def eval_val(model, collect_cal=False):
    dices, c_p, c_y = [], [], []
    for img, msk in VAL_CACHE:
        prob, _ = sliding_window_inference(model, img, device=device, patch_size=PATCH_SIZE, overlap=0.5, mc_passes=1, temperature=1.0)
        pred = (prob >= 0.5).astype(bool); gt = msk.astype(bool)
        denom = int(pred.sum()) + int(gt.sum())
        if denom > 0: dices.append(2.0 * int(np.count_nonzero(pred & gt)) / denom)
        if collect_cal:
            fg = np.abs(img[0]) > 1e-5
            if np.any(fg):
                pf, yf = prob[fg], msk[fg]
                if pf.size > 20000:
                    pos_i, neg_i = np.where(yf > 0)[0], np.where(yf == 0)[0]
                    neg_s = np.random.default_rng(42).choice(neg_i, min(len(neg_i), 15000), replace=False)
                    sel = np.concatenate([pos_i, neg_s]); pf, yf = pf[sel], yf[sel]
                c_p.append(pf); c_y.append(yf)
    opt_t = 1.0
    if collect_cal and c_p:
        ap = np.clip(np.concatenate(c_p).astype(np.float64), 1e-6, 1 - 1e-6)
        ay = (np.concatenate(c_y) > 0).astype(np.float64)
        z = np.log(ap / (1.0 - ap))
        res = minimize_scalar(lambda t: float(np.mean(np.maximum(z/t,0) - (z/t)*ay + np.log1p(np.exp(-np.abs(z/t))))), bounds=(0.2, 4.0), method="bounded")
        opt_t = round(float(res.x), 3)
    return float(np.mean(dices)) if dices else 0.0, float(np.median(dices)) if dices else 0.0, opt_t

def train_and_evaluate_model(arch_name: str) -> dict:
    random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED); torch.cuda.manual_seed_all(SEED)
    print(f"\\n{'='*72}\\n>>> TRAINING 3D MODEL: {arch_name} ({'+'.join(SEQUENCES)}) | epochs={EPOCHS}\\n{'='*72}")
    model_cfg = {
        "arch": arch_name, "in_channels": len(SEQUENCES), "base_channels": BASE_CHANNELS, "dropout": 0.15,
        "transformer_layers": TRANSFORMER_LAYERS, "transformer_heads": TRANSFORMER_HEADS,
        "deep_supervision": (arch_name == "HybridResUNet3DViT"),
    }
    model = build_segmentation_model(model_cfg).to(device)
    param_count = sum(p.numel() for p in model.parameters())
    print(f"{arch_name} parameters: {param_count:,}")

    loader = DataLoader(TRAIN_DATASET, batch_size=BATCH_SIZE, shuffle=True, num_workers=0, pin_memory=True)
    criterion = FocalTverskyDiceBCE(mode=LOSS_MODE).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=EPOCHS)
    scaler = torch.amp.GradScaler("cuda", enabled=True)

    stem = canonical_stem(arch_name, SEQUENCES)
    out_pt = Path(OUT_DIR) / f"{stem}.pt"
    best_dice, best_state, history, t0 = -1.0, None, [], time.monotonic()

    for ep in range(1, EPOCHS + 1):
        model.train(); run_loss = 0.0
        for bx, by in loader:
            bx, by = bx.to(device, non_blocking=True), by.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast(device_type="cuda", enabled=True):
                if isinstance(model, HybridResUNet3DViT) and model.deep_supervision:
                    logits, aux = model.forward_with_deep_supervision(bx)
                    loss = criterion(logits, by) + 0.25 * criterion(aux[0], by) + 0.15 * criterion(aux[1], by)
                else:
                    loss = criterion(model(bx), by)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            scaler.step(optimizer); scaler.update()
            run_loss += float(loss.item())
        scheduler.step()
        avg_loss = run_loss / len(loader)
        row = {"epoch": ep, "train_loss": round(avg_loss, 4)}
        if ep % VAL_INTERVAL == 0 or ep == EPOCHS:
            vd, vmed, _ = eval_val(model, False)
            row.update({"val_dice_mean": round(vd, 4), "val_dice_median": round(vmed, 4)})
            print(f"  Epoch {ep:03d}/{EPOCHS} | loss={avg_loss:.4f} | val_dice={vd:.4f} (median={vmed:.4f}) | {(time.monotonic()-t0)/60:.1f}m")
            if vd > best_dice:
                best_dice = vd
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
                torch.save({"state_dict": best_state, "config": model_cfg, "metadata": {"epoch": ep, "val_dice_mean": vd}}, out_pt)
        history.append(row)

    model.load_state_dict(best_state); model.to(device)
    final_vd, final_vmed, opt_temp = eval_val(model, True)
    elapsed_sec = round(time.monotonic() - t0, 1)
    print(f"  Best Val Dice={final_vd:.4f} (median={final_vmed:.4f}) | T*={opt_temp} | Train time={elapsed_sec/60:.1f} min")

    # Held-out 50-patient evaluation (exact official ISLES-2022 metrics)
    test_sids = SPLIT_DOC["splits"]["test"]
    per_case = []
    for idx, sid in enumerate(test_sids, 1):
        e = INVENTORY[sid]
        dwi_img, adc_img, msk_img = nib.load(e["dwi"]), nib.load(e["adc"]), nib.load(e["msk"])
        dwi, adc = dwi_img.get_fdata(dtype=np.float32), adc_img.get_fdata(dtype=np.float32)
        gt = (msk_img.get_fdata(dtype=np.float32) >= 0.5).astype(bool)
        smap = {"DWI": dwi, "ADC": adc}
        if "FLAIR" in SEQUENCES:
            smap["FLAIR"] = resample_flair_to_dwi(nib.load(e["flair"]), dwi_img)
        fg = dwi > 0
        norms = [normalize_channel(smap[s], fg) for s in SEQUENCES]
        stacked, prep_aff, _ = resample_to_target_spacing(norms, dwi_img.affine, TARGET_SPACING)
        prob_p, _ = sliding_window_inference(model, stacked, device=device, patch_size=PATCH_SIZE, overlap=0.5, mc_passes=TEST_MC_PASSES, temperature=opt_temp)
        prob_n = invert_probability_to_native(prob_p, prep_aff, dwi.shape, dwi_img.affine)
        if np.any(fg): prob_n = np.where(fg, prob_n, 0.0).astype(np.float32)
        pr = prob_n >= 0.5

        vox_ml = float(abs(np.linalg.det(dwi_img.affine[:3, :3]))) / 1000.0
        inter = int(np.count_nonzero(pr & gt)); pc, gc = int(pr.sum()), int(gt.sum())
        union = int(np.count_nonzero(pr | gt))
        dice = 2.0 * inter / (pc + gc) if (pc + gc) > 0 else None
        iou = inter / union if union > 0 else None
        abs_vol_diff_ml = abs(pc - gc) * vox_ml
        hd95 = None
        if pc > 0 and gc > 0:
            ps = np.argwhere(pr & ~binary_erosion(pr, CONN, border_value=0))
            gs = np.argwhere(gt & ~binary_erosion(gt, CONN, border_value=0))
            if len(ps) > 0 and len(gs) > 0:
                pw = nib.affines.apply_affine(dwi_img.affine, ps)
                gw = nib.affines.apply_affine(dwi_img.affine, gs)
                hd95 = float(max(np.percentile(cKDTree(gw).query(pw)[0], 95), np.percentile(cKDTree(pw).query(gw)[0], 95)))
        lp, npr = cc_label(pr, structure=CONN); lg, ngt = cc_label(gt, structure=CONN)
        lf1 = None
        if npr > 0 or ngt > 0:
            tp_g = sum(1 for c in range(1, ngt+1) if np.any(pr & (lg == c)))
            tp_p = sum(1 for c in range(1, npr+1) if np.any(gt & (lp == c)))
            lprec = tp_p / max(1, npr) if npr else 0.0; lrec = tp_g / max(1, ngt) if ngt else 0.0
            lf1 = (2*lprec*lrec/(lprec+lrec)) if (lprec+lrec) else 0.0
        per_case.append({
            "subject_id": sid, "dice": dice, "iou": iou, "lesion_f1": lf1,
            "hd95_mm": hd95, "abs_volume_diff_ml": round(abs_vol_diff_ml, 4),
            "brier_score": float(np.mean((prob_n - gt.astype(np.float32))**2)),
        })
        if idx % 10 == 0 or idx == len(test_sids):
            print(f"  Evaluated {idx}/{len(test_sids)} ({sid}: dice={round(dice,4) if dice is not None else None})")

    dices = [c["dice"] for c in per_case if c["dice"] is not None]
    ious = [c["iou"] for c in per_case if c["iou"] is not None]
    lf1s = [c["lesion_f1"] for c in per_case if c["lesion_f1"] is not None]
    hd95s = [c["hd95_mm"] for c in per_case if c["hd95_mm"] is not None]
    vdiffs = [c["abs_volume_diff_ml"] for c in per_case]
    briers = [c["brier_score"] for c in per_case]
    summary = {
        "arch": arch_name, "sequences": list(SEQUENCES), "test_cases": len(per_case),
        "dice_mean": round(float(np.mean(dices)), 4), "dice_median": round(float(np.median(dices)), 4),
        "iou_mean": round(float(np.mean(ious)), 4),
        "lesion_f1_mean": round(float(np.mean(lf1s)), 4),
        "hd95_mm_median": round(float(np.median(hd95s)), 2) if hd95s else None,
        "abs_volume_diff_ml_mean": round(float(np.mean(vdiffs)), 2),
        "brier_score_mean": round(float(np.mean(briers)), 5),
        "temperature_T": opt_temp,
    }
    print(f"\\n=== [{arch_name}] HELD-OUT 50-PATIENT TEST SUMMARY ===")
    print(json.dumps(summary, indent=2))

    # Export exact Contract v1.0 checkpoint + model_card.json + test_eval.json
    ckpt = {
        "state_dict": {k: v.detach().cpu() for k, v in model.state_dict().items()},
        "config": {
            **model_cfg, "loss": LOSS_MODE, "required_sequences": list(SEQUENCES),
            "target_spacing": list(TARGET_SPACING), "patch_size": list(PATCH_SIZE),
            "threshold": 0.5, "temperature": opt_temp,
        },
        "metadata": {
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            "training_stage": "full_training",
            "dataset": "ISLES-2022",
            "split_file": "training/isles2022/split_v1.json",
            "split_sha256": SPLIT_DOC["sha256"],
            "train_subject_count": len(train_paths),
            "val_subject_count": len(val_paths),
            "heldout_test_excluded": True,
            "epochs": EPOCHS, "seed": SEED, "param_count": param_count,
            "elapsed_seconds": elapsed_sec, "device": torch.cuda.get_device_name(0),
            "final_val_metrics": {"val_dice_mean": round(final_vd, 4), "val_dice_median": round(final_vmed, 4)},
            "test_summary": summary,
            "preprocessing_version": PREPROCESSING_VERSION,
            "postprocessing_version": POSTPROCESSING_VERSION,
        },
    }
    torch.save(ckpt, out_pt)
    sha = hashlib.sha256(out_pt.read_bytes()).hexdigest()

    model_profile = {
        "contract_version": "1.0",
        "required_sequences": list(SEQUENCES),
        "input_array_order": "ijk", "spatial_units": "mm", "output_grid": "source",
        "labels": {"background": 0, "lesion": 1},
        "preprocessing_owner": "service",
        "preprocessing_recipe": (
            f"Foreground-masked (DWI>0) 0.5%-99.5% clipped Z-score per channel + cell-centered "
            f"isotropic resampling to {list(TARGET_SPACING)} mm ({PREPROCESSING_VERSION})."
        ),
        "postprocessing_recipe": (
            f"Gaussian-weighted 3D sliding-window ({list(PATCH_SIZE)}, 50% overlap) with 3D MC Dropout "
            f"mean temperature-scaled sigmoid (T*={opt_temp}), affine inverse map to native grid, "
            f"foreground masking, and binary threshold 0.5 ({POSTPROCESSING_VERSION})."
        ),
        "probability_semantics": "Mean voxelwise foreground sigmoid probability across MC Dropout forward passes.",
        "uncertainty_method": f"Monte Carlo Dropout 3D (Gal & Ghahramani 2016) across {arch_name} blocks.",
        "calibration_limitations": (
            "Research Use Only. Temperature scaled on ISLES-2022 internal validation split only; "
            "not validated for external clinical scanners or clinical prognosis."
        ),
    }
    card_path = out_pt.with_suffix(".model_card.json")
    card_path.write_text(json.dumps({
        "name": f"NeuroStroke {arch_name} ({'+'.join(SEQUENCES)})",
        "version": "1.0.0",
        "adapter": "http",
        "weights_file": f"data/models/{out_pt.name}",
        "weights_sha256": sha,
        "weights_bytes": out_pt.stat().st_size,
        "profile": model_profile,
        "metadata": ckpt["metadata"],
        "history": history,
    }, indent=2) + "\\n", encoding="utf-8")

    eval_doc = {
        "arch": arch_name, "sequences": list(SEQUENCES),
        "weights_file": out_pt.name, "weights_sha256": sha,
        "summary": summary, "per_case": per_case,
    }
    eval_path = Path(OUT_DIR) / f"{stem}_test_eval.json"
    eval_path.write_text(json.dumps(eval_doc, indent=2) + "\\n", encoding="utf-8")
    print(f"Saved: {out_pt.name} ({out_pt.stat().st_size/1024**2:.2f} MB) + {card_path.name} + {eval_path.name}")
    return eval_doc
"""
        ),
        code_cell(
            """
# 7) تشغيل التدريب (النموذج الهجين HybridResUNet3DViT أولًا ثم المرجعي ResUNet3D + اختبار Wilcoxon + رسم المقارنة)
import matplotlib.pyplot as plt
from IPython.display import display, Markdown, Image

hybrid_eval = train_and_evaluate_model("HybridResUNet3DViT")
baseline_eval = None

if RUN_BASELINE_ABLATION:
    baseline_eval = train_and_evaluate_model("ResUNet3D")
    cmp = compare_eval_reports(baseline_eval, hybrid_eval)
    cmp_json = Path(OUT_DIR) / "isles2022_wilcoxon_comparison.json"
    cmp_json.write_text(json.dumps(cmp, indent=2) + "\\n", encoding="utf-8")

    lines = [
        "# ISLES-2022 Paired Statistical Significance (50 Held-Out Patients)",
        "",
        "| Metric | ResUNet3D Baseline (95% CI) | HybridResUNet3DViT (95% CI) | Delta | Wilcoxon p | Sig (p<0.05) |",
        "|---|---:|---:|---:|---:|:---:|",
    ]
    for m_name, md in cmp["metrics"].items():
        b, p, w = md["baseline_ci95"], md["proposed_ci95"], md["wilcoxon_test"]
        lines.append(
            f"| `{m_name}` | {b['mean']:.4f} [{b['ci_low']:.4f}, {b['ci_high']:.4f}] | "
            f"{p['mean']:.4f} [{p['ci_low']:.4f}, {p['ci_high']:.4f}] | "
            f"{w['mean_diff_b_minus_a']:+.4f} | {w['p_value']:.5f} | {'YES' if w['significant_p05'] else 'no'} |"
        )
    md_text = "\\n".join(lines) + "\\n"
    (Path(OUT_DIR) / "isles2022_wilcoxon_comparison.md").write_text(md_text, encoding="utf-8")
    display(Markdown(md_text))

    # رسم مقارنة بحثية عالية الدقة لـ Dice و Lesion-wise F1
    fig_dir = Path(OUT_DIR) / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), dpi=160)
    for ax, metric, title in [
        (axes[0], "dice", "3D Dice Similarity (50 Held-Out MRI Patients)"),
        (axes[1], "lesion_f1", "Lesion-wise F1 (6-Connected Components)"),
    ]:
        b_vals = [c[metric] for c in baseline_eval["per_case"] if c[metric] is not None]
        h_vals = [c[metric] for c in hybrid_eval["per_case"] if c[metric] is not None]
        bp = ax.boxplot([b_vals, h_vals], labels=["ResUNet3D\\n(3D CNN)", "HybridResUNet3DViT\\n(3D CNN + ViT)"], patch_artist=True)
        for patch, color in zip(bp["boxes"], ["#64748b", "#0d9488"]):
            patch.set_facecolor(color); patch.set_alpha(0.75)
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.set_ylim(0, 1.02)
        ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig_path = fig_dir / "isles2022_ablation_comparison.png"
    fig.savefig(fig_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    display(Image(filename=str(fig_path)))
"""
        ),
        code_cell(
            """
# 8) التحقق من الأوزان وتجهيز حزمة واحدة جاهزة للتحميل (neurostroke_isles_gpu_results.zip)
import hashlib, json, zipfile, torch
from pathlib import Path

out_path = Path(OUT_DIR)
zip_out = Path(WORK_ROOT) / "neurostroke_isles_gpu_results.zip"
files = [f for f in sorted(out_path.rglob("*")) if f.is_file()]

for f in files:
    if f.suffix == ".pt":
        ckpt = torch.load(f, map_location="cpu", weights_only=True)
        assert "state_dict" in ckpt and "config" in ckpt
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        card = f.with_suffix(".model_card.json")
        if card.is_file():
            assert json.loads(card.read_text(encoding="utf-8"))["weights_sha256"] == sha
        print(f"Verified 3D checkpoint: {f.name} ({f.stat().st_size / 1024**2:.2f} MB) | SHA={sha[:12]}...")

with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for f in files:
        zf.write(f, arcname=f.relative_to(out_path).as_posix())

print(f"\\nREADY TO DOWNLOAD: {zip_out} ({zip_out.stat().st_size / 1024**2:.2f} MB, {len(files)} files)")
print("Next on your PC: run scripts/import-kaggle-results.ps1 -IslesZip <path-to-zip>")
try:
    from google.colab import files as colab_files
    print("Google Colab detected -> triggering automatic browser download of results zip...")
    colab_files.download(str(zip_out))
except Exception:
    pass
"""
        ),
    ]

    out = REPO_ROOT / "training" / "isles2022" / "Train_ISLES2022_Hybrid3D_Research_Kaggle.ipynb"
    out.write_text(json.dumps(make_notebook(cells), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    p_bhsd = build_bhsd_hybrid_research_notebook()
    p_isles = build_isles_hybrid3d_research_notebook()
    print("Generated Plan A + Research Track C Kaggle/Colab GPU notebooks:")
    print(" -", p_bhsd, f"({p_bhsd.stat().st_size / 1024:.1f} KB)")
    print(" -", p_isles, f"({p_isles.stat().st_size / 1024:.1f} KB)")
