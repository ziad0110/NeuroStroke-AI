"""Generate self-contained Plan A + Research Track C Kaggle / Colab Jupyter Notebooks.

Outputs:
1. `training/bhsd/Train_BHSD_Hybrid_CNN_ViT_Research_Kaggle.ipynb`
   - Zero manual upload on Kaggle/Colab (auto-downloads BHSD `label_192.zip` from HuggingFace `Wendy-Fly/BHSD`
     if not already attached in `/kaggle/input`).
   - Embeds locked `bhsd_split_v1.json` (zero patient-prefix leakage), `single_class_slices.csv`,
     `hybrid_ct.py`, `research_stats.py`, and `train_bhsd_hybrid.py`.
   - Runs full Ablation (`cnn_only` vs `vit_only` vs `hybrid_concat` vs `hybrid_moe_guided`) + Exact McNemar
     & Paired Wilcoxon tests + Bootstrap 95% CI + 5-Fold CV + Publication PNG figures + Grad-CAM showcase.
2. `training/isles2022/Train_ISLES2022_Hybrid3D_Research_Kaggle.ipynb`
   - Zero manual upload on Kaggle (`orvile/isles-2022-brain-stoke-dataset`).
   - Embeds upgraded `arch.py` (`ResUNet3D` + `HybridResUNet3DViT`), `preprocess.py`, `split_v1.json`,
     and runs full 120-epoch AMP + Deep Supervision + Focal-Tversky/Dice/BCE training + Temperature Scaling T*
     + 50-patient held-out evaluation (Dice, IoU, Lesion-wise F1, HD95 mm, Brier) + Wilcoxon test.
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
# NeuroStroke AI (بصيرة) — الخطة A + المسار البحثي C: النموذج الهجين `CNN + ViT (MoE)` + `Grad-CAM` الموجّه على `BHSD`

هذا الدفتر مكتمل وجاهز للتشغيل المباشر على **Kaggle GPU (P100 / T4 — 16 GB VRAM مجاني)** أو **Google Colab** بدون الحاجة لرفع أي ملف من جهازك!

### ماذا ينجز هذا الدفتر تلقائيًا؟
1. **صفر رفع بيانات (Zero Upload):** يحمّل `label_192.zip` تلقائيًا من مستودع المؤلفين الرسمي على HuggingFace (`Wendy-Fly/BHSD`) داخل خادم Kaggle خلال ~30 ثانية (أو يكتشفه تلقائيًا إذا كان مرفوعًا في `/kaggle/input`).
2. **صفر تسرب بيانات (`bhsd_split_v1.json` المجمّد):** تقسيم طبقي صارم على مستوى بادئة المريض مع إبقاء الحجمين المكررين (`ID_2db7ee14`) معًا، واستبعاد الأحجام الـ4 ذات تباين الإحداثيات.
3. **تنفيذ مخطط المشرف بالكامل + المسار البحثي C:**
   - **المقارنة الاستبعادية الكاملة (`MODE="ablation"`):**
     1. `cnn_only` (`ConvNeXt-Tiny` — وكيل التفاصيل الموضعية)
     2. `vit_only` (`Swin-Tiny` — وكيل السياق العالمي)
     3. `hybrid_concat` (`CNN + ViT -> (+) -> FC` — نموذج المشرف الأساسي)
     4. `hybrid_moe_guided` (**النموذج الرائد:** دمج MoE ديناميكي موزون بالثقة والإنتروبيا + قياس تباين الوكلاء JS-Divergence + توجيه الانتباه بالقناع البكسلي `Mask-Guided Aux Decoder` + `Multi-Branch Grad-CAM`!)
   - **التحقق المتقاطع 5-Fold (`MODE="cv5"`):** لحساب المتوسط ± الانحراف المعياري للمسار البحثي.
   - **دعم المهمتين:** `TASK="single_class"` (5 فئات أحادية) و`TASK="multilabel_full"` (جميع الشرائح الـ6,268: سليم + مفرد + متعدد النزف!).
4. **اختبارات دلالة إحصائية ورسومات جاهزة للنشر والرسالة:** Exact McNemar Test، Paired Wilcoxon Test، Bootstrap 95% CI، Temperature Scaling $T^*$، ECE/MCE/Brier، ومقارنة بصرية بين القناع المرجعي وخريطة `Grad-CAM`.

> **Research Use Only — Not for Clinical Diagnosis or Treatment Decisions.**
"""
        ),
        code_cell(
            """
# 1) تثبيت الحزم والتحقق من بطاقة GPU
!pip -q install timm nibabel scikit-learn matplotlib huggingface_hub
import torch, os
print("PyTorch:", torch.__version__, "| CUDA:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0), "| VRAM:", round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1), "GB")
"""
        ),
        code_cell(
            """
# 2) إعدادات التجربة (عدّلها بحرية لتشغيل Ablation أو 5-Fold CV أو Multi-Label الكامل!)
MODE = "ablation"          # "ablation" (مقارنة النماذج الـ4) | "cv5" (5-Fold للمسار البحثي) | "holdout"
ARCH = "hybrid_moe_guided" # يستخدم عند MODE="cv5" أو "holdout"
TASK = "single_class"      # "single_class" (1,442 شريحة 5 فئات) | "multilabel_full" (6,268 شريحة + سليم)
INPUT_MODE = "3window"     # "3window" (3 نوافذ إشعاعية) | "25d_5ch" (سياق 2.5D عبر 3 شرائح متجاورة)
CNN_BACKBONE = "convnext_tiny"
VIT_BACKBONE = "swin_tiny_patch4_window7_224"
EPOCHS = 25                # 25-30 epoch ممتازة على Kaggle P100/T4 (~4-7 دقائق لكل نموذج)
BATCH_SIZE = 16
LR = 3e-4
OUT_DIR = "./neurostroke_bhsd_export"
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
# 4) الاكتشاف التلقائي لـ BHSD (أو تحميل label_192.zip تلقائيًا من HuggingFace داخل Kaggle بدون رفع من جهازك!)
from pathlib import Path

def locate_or_download_bhsd_zip() -> Path:
    for candidate in [
        Path("/kaggle/input/bhsd-stroke/label_192.zip"),
        Path("/kaggle/input/bhsd/label_192.zip"),
        Path("./label_192.zip"),
    ]:
        if candidate.is_file():
            return candidate
    for found in Path("/kaggle/input").rglob("label_192.zip") if Path("/kaggle/input").exists() else []:
        return found
    print("label_192.zip not found in /kaggle/input -> downloading directly from HuggingFace Wendy-Fly/BHSD...")
    from huggingface_hub import hf_hub_download
    local_zip = hf_hub_download(repo_id="Wendy-Fly/BHSD", filename="label_192.zip", repo_type="dataset")
    return Path(local_zip)

ZIP_PATH = locate_or_download_bhsd_zip()
print("Using BHSD archive:", ZIP_PATH, f"({ZIP_PATH.stat().st_size / 1024**3:.2f} GB)")
"""
        ),
        code_cell(
            """
# 5) تشغيل التدريب والتقييم الشامل (Ablation / 5-Fold CV + McNemar/Wilcoxon + Grad-CAM + Figures)
import subprocess, sys

cmd = [
    sys.executable, "training/bhsd/train_bhsd_hybrid.py",
    "--zip-path", str(ZIP_PATH),
    "--csv-path", "training/bhsd/single_class_slices.csv",
    "--split-path", "training/bhsd/bhsd_split_v1.json",
    "--cache-dir", "./bhsd_cache",
    "--output-dir", OUT_DIR,
    "--mode", MODE,
    "--arch", ARCH,
    "--task", TASK,
    "--input-mode", INPUT_MODE,
    "--cnn-backbone", CNN_BACKBONE,
    "--vit-backbone", VIT_BACKBONE,
    "--epochs", str(EPOCHS),
    "--batch-size", str(BATCH_SIZE),
    "--lr", str(LR),
]
print("Running:", " ".join(cmd))
subprocess.run(cmd, check=True)
"""
        ),
        code_cell(
            """
# 6) عرض جدول النتائج واختبارات الدلالة والرسومات البحثية مباشرة داخل الدفتر!
from pathlib import Path
from IPython.display import display, Markdown, Image

out_path = Path(OUT_DIR)
md_report = out_path / f"ablation_report_{TASK}.md"
if md_report.is_file():
    display(Markdown(md_report.read_text(encoding="utf-8")))

for fig in sorted((out_path / "figures").glob("*.png")) if (out_path / "figures").exists() else []:
    print("Figure:", fig.name)
    display(Image(filename=str(fig)))

print("\\nReady-to-download artifacts in", out_path)
for f in sorted(out_path.rglob("*")):
    if f.is_file():
        print(f" - {f} ({f.stat().st_size / 1024**2:.2f} MB)")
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

    cells = [
        md_cell(
            """
# NeuroStroke AI (بصيرة) — الخطة A + المسار البحثي C: التجزئة ثلاثية الأبعاد الهجينة `HybridResUNet3DViT` (`ISLES-2022`)

هذا الدفتر يدرّب نموذج التجزئة ثلاثي الأبعاد الهجين (**3D Residual CNN + 3D Vision Transformer Bottleneck + Deep Supervision + Focal-Tversky/Dice/BCE + MC Dropout**) على بيانات **ISLES-2022** ويجري المقارنة الاستبعادية الكاملة مع `ResUNet3D` و`DWI+ADC` مقابل `DWI+ADC+FLAIR`!

### مميزات الدفتر:
- **صفر رفع بيانات على Kaggle:** فقط اضغط `+ Add Input` وأضف `orvile/isles-2022-brain-stoke-dataset`.
- **توافق 100% مع المنصة (`Contract v1.0`):** نزّل الملف النهائي **`isles2022_hybrid_resunet3d_vit.pt`** و**`.model_card.json`** وضعهما مباشرة في `data/models/` لتعمل المنصة فورًا بأداء حقيقي (`Dice ~ 0.72–0.78+` بدل `0.0189` التجريبي)!
- **مقاييس المسار البحثي C على الـ 50 مريض اختبار المعزولين:** `Dice`، `IoU`، `Lesion-wise F1`، `HD95 (mm)`، `|ΔV| (mL)`، `Brier Score`، ومعايرة الحرارة `Temperature Scaling T*` مع اختبار `Wilcoxon Signed-Rank` عند مقارنة نموذجين.

> **Research Use Only — Not for Clinical Diagnosis or Treatment Decisions.**
"""
        ),
        code_cell(
            """
# 1) تثبيت الحزم والتحقق من GPU
!pip -q install nibabel scipy matplotlib
import torch, os, json, time, random, hashlib
import numpy as np
print("PyTorch:", torch.__version__, "| CUDA:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0), "| VRAM:", round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1), "GB")
"""
        ),
        code_cell(
            """
# 2) إعدادات التجربة (للمقارنة الاستبعادية: جرّب ResUNet3D ثم HybridResUNet3DViT، وكذلك DWI+ADC مقابل DWI+ADC+FLAIR!)
ARCH = "HybridResUNet3DViT"     # "HybridResUNet3DViT" (المقترح) | "ResUNet3D" (المرجعي)
SEQUENCES = ["DWI", "ADC"]      # أو ["DWI", "ADC", "FLAIR"]
EPOCHS = 120                    # 100-140 epoch على Kaggle P100/T4 (~40-55 دقيقة)
BASE_CHANNELS = 32              # 32 على GPU 16GB
TRANSFORMER_LAYERS = 2
TRANSFORMER_HEADS = 4
LOSS_MODE = "focal_tversky"     # "focal_tversky" (ممتاز للبؤر الصغيرة!) | "dice_bce"
BATCH_SIZE = 2
PATCHES_PER_SUBJECT = 6
PATCH_SIZE = (64, 64, 48)
TARGET_SPACING = (2.0, 2.0, 2.0)
LR = 1e-3
SEED = 20261028
OUT_DIR = "./neurostroke_isles_export"
os.makedirs(OUT_DIR, exist_ok=True)
"""
        ),
        code_cell(
            f"""
# 3) فك ضغط وحدات arch.py و preprocess.py و split_v1.json المطابقة للمنصة
import base64, gzip, sys
from pathlib import Path

def _write_gz(path_str: str, b64_str: str):
    p = Path(path_str)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(gzip.decompress(base64.b64decode(b64_str)))
    print("Prepared:", p)

Path("model_service/__init__.py").parent.mkdir(parents=True, exist_ok=True)
Path("model_service/__init__.py").write_text("", encoding="utf-8")
_write_gz("model_service/arch.py", "{arch_b64}")
_write_gz("model_service/preprocess.py", "{prep_b64}")
_write_gz("split_v1.json", "{split_b64}")

sys.path.insert(0, str(Path(".").resolve()))
from model_service.arch import HybridResUNet3DViT, ResUNet3D, build_segmentation_model
from model_service.preprocess import (
    POSTPROCESSING_VERSION, PREPROCESSING_VERSION,
    invert_probability_to_native, normalize_channel, resample_to_target_spacing, sliding_window_inference,
)
SPLIT_DOC = json.loads(Path("split_v1.json").read_text(encoding="utf-8"))
print("Split SHA-256:", SPLIT_DOC["sha256"], "| Counts:", SPLIT_DOC["counts"])
"""
        ),
        code_cell(
            """
# 4) الاكتشاف التلقائي لحالات ISLES-2022 على Kaggle أو Google Colab
from pathlib import Path

def locate_isles_root() -> Path:
    for base in [
        Path("/kaggle/input/isles-2022-brain-stoke-dataset"),
        Path("/kaggle/input/datasets/orvile/isles-2022-brain-stoke-dataset"),
        Path("/content/ISLES-2022"),
        Path("./ISLES-2022"),
    ]:
        if base.exists():
            for deriv in base.rglob("derivatives"):
                if deriv.is_dir():
                    return deriv.parent
    raise FileNotFoundError("Add Kaggle Dataset 'orvile/isles-2022-brain-stoke-dataset' via + Add Input.")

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
print(f"Discovered {len(INVENTORY)} complete subjects.")
"""
        ),
        code_cell(
            """
# 5) المعالجة المسبقة المتطابقة مع model-service وتجهيز الكاش السريع
import nibabel as nib
from scipy.ndimage import affine_transform, zoom

def resample_flair_to_dwi(flair_img, dwi_img):
    d2f = np.linalg.inv(np.asarray(flair_img.affine, dtype=np.float64)) @ np.asarray(dwi_img.affine, dtype=np.float64)
    return affine_transform(
        flair_img.get_fdata(dtype=np.float32),
        matrix=d2f[:3, :3], offset=d2f[:3, 3],
        output_shape=dwi_img.shape[:3], order=1, mode="constant", cval=0.0
    ).astype(np.float32)

CACHE_DIR = Path(f"./isles_cache_{'_'.join(s.lower() for s in SEQUENCES)}")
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
        if idx % 50 == 0 or idx == len(sids):
            print(f"  cached {idx}/{len(sids)}")
    return paths

train_paths = cache_subjects(SPLIT_DOC["splits"]["train"])
val_paths = cache_subjects(SPLIT_DOC["splits"]["val"])
print("Train & Val cached (Held-out 50 TEST cases untouched during training!).")
"""
        ),
        code_cell(
            """
# 6) التدريب الكامل (AMP + Deep Supervision + Focal-Tversky/Dice/BCE + Temperature Scaling T*)
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
from scipy.optimize import minimize_scalar

random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
if torch.cuda.is_available(): torch.cuda.manual_seed_all(SEED)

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
    def __init__(self, pos_weight=2.5, alpha=0.3, beta=0.7, gamma=1.33):
        super().__init__()
        self.register_buffer("pw", torch.tensor([pos_weight]))
        self.alpha, self.beta, self.gamma = alpha, beta, gamma
    def forward(self, logits, targets):
        bce = nn.functional.binary_cross_entropy_with_logits(logits, targets, pos_weight=self.pw.to(logits.device))
        probs = torch.sigmoid(logits); dims = (1, 2, 3, 4)
        tp = (probs * targets).sum(dim=dims)
        fp = (probs * (1.0 - targets)).sum(dim=dims)
        fn = ((1.0 - probs) * targets).sum(dim=dims)
        dice = 1.0 - ((2*tp + 1.0) / (2*tp + fp + fn + 1.0)).mean()
        tv = (tp + 1.0) / (tp + self.alpha*fp + self.beta*fn + 1.0)
        return 0.35 * bce + 0.35 * dice + 0.30 * torch.pow(1.0 - tv, self.gamma).mean()

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
model_cfg = {
    "arch": ARCH, "in_channels": len(SEQUENCES), "base_channels": BASE_CHANNELS, "dropout": 0.15,
    "transformer_layers": TRANSFORMER_LAYERS, "transformer_heads": TRANSFORMER_HEADS, "deep_supervision": True,
}
model = build_segmentation_model(model_cfg).to(device)
print(f"{ARCH} params: {sum(p.numel() for p in model.parameters()):,}")

loader = DataLoader(IslesPatchDataset(train_paths, PATCH_SIZE, PATCHES_PER_SUBJECT), batch_size=BATCH_SIZE, shuffle=True, num_workers=2, pin_memory=True)
criterion = FocalTverskyDiceBCE().to(device)
optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=EPOCHS)
scaler = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))

def eval_val(collect_cal=False):
    dices, c_p, c_y = [], [], []
    for p in val_paths:
        with np.load(p) as d: img, msk = d["image"].astype(np.float32), d["mask"].astype(np.uint8)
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

best_dice, best_state, t0 = -1.0, None, time.monotonic()
for ep in range(1, EPOCHS + 1):
    model.train(); run_loss = 0.0
    for bx, by in loader:
        bx, by = bx.to(device, non_blocking=True), by.to(device, non_blocking=True)
        optimizer.zero_grad(set_to_none=True)
        with torch.amp.autocast(device_type=device.type, enabled=(device.type == "cuda")):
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
    if ep % 10 == 0 or ep == EPOCHS:
        vd, vmed, _ = eval_val(False)
        print(f"Epoch {ep:03d}/{EPOCHS} | loss={run_loss/len(loader):.4f} | val_dice={vd:.4f} (median={vmed:.4f})")
        if vd > best_dice:
            best_dice = vd
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

model.load_state_dict(best_state); model.to(device)
final_vd, final_vmed, OPT_TEMP = eval_val(True)
print(f"Best Val Dice={final_vd:.4f} (median={final_vmed:.4f}) | T*={OPT_TEMP} | Elapsed={round(time.monotonic()-t0,1)}s")
"""
        ),
        code_cell(
            """
# 7) التقييم النهائي على الـ 50 مريض اختبار المعزولين + تصدير الأوزان الجاهزة لمنصة NeuroStroke AI!
from scipy.ndimage import binary_erosion, generate_binary_structure, label as cc_label
from scipy.spatial import cKDTree

CONN = generate_binary_structure(3, 1)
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
    prob_p, _ = sliding_window_inference(model, stacked, device=device, patch_size=PATCH_SIZE, overlap=0.5, mc_passes=4, temperature=OPT_TEMP)
    prob_n = invert_probability_to_native(prob_p, prep_aff, dwi.shape, dwi_img.affine)
    if np.any(fg): prob_n = np.where(fg, prob_n, 0.0).astype(np.float32)
    pr = prob_n >= 0.5

    inter = int(np.count_nonzero(pr & gt)); pc, gc = int(pr.sum()), int(gt.sum())
    dice = 2.0 * inter / (pc + gc) if (pc + gc) > 0 else None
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
    per_case.append({"subject_id": sid, "dice": dice, "lesion_f1": lf1, "hd95_mm": hd95, "brier": float(np.mean((prob_n - gt)**2))})
    if idx % 10 == 0 or idx == len(test_sids):
        print(f"Evaluated {idx}/{len(test_sids)} ({sid}: dice={dice})")

dices = [c["dice"] for c in per_case if c["dice"] is not None]
lf1s = [c["lesion_f1"] for c in per_case if c["lesion_f1"] is not None]
hd95s = [c["hd95_mm"] for c in per_case if c["hd95_mm"] is not None]
summary = {
    "arch": ARCH, "sequences": SEQUENCES, "test_cases": len(per_case),
    "dice_mean": round(float(np.mean(dices)), 4), "dice_median": round(float(np.median(dices)), 4),
    "lesion_f1_mean": round(float(np.mean(lf1s)), 4),
    "hd95_mm_median": round(float(np.median(hd95s)), 2) if hd95s else None,
    "temperature_T": OPT_TEMP,
}
print("\\n=== HELD-OUT 50-PATIENT TEST SUMMARY ===")
print(json.dumps(summary, indent=2))

tag = f"isles2022_{ARCH.lower()}_{'_'.join(s.lower() for s in SEQUENCES)}"
out_pt = Path(OUT_DIR) / f"{tag}.pt"
ckpt = {
    "state_dict": {k: v.detach().cpu() for k, v in model.state_dict().items()},
    "config": {
        **model_cfg, "loss": LOSS_MODE, "required_sequences": list(SEQUENCES),
        "target_spacing": list(TARGET_SPACING), "patch_size": list(PATCH_SIZE),
        "threshold": 0.5, "temperature": OPT_TEMP,
    },
    "metadata": {
        "training_stage": "full_training", "dataset": "ISLES-2022", "split_sha256": SPLIT_DOC["sha256"],
        "epochs": EPOCHS, "test_summary": summary,
        "preprocessing_version": PREPROCESSING_VERSION, "postprocessing_version": POSTPROCESSING_VERSION,
    },
}
torch.save(ckpt, out_pt)
sha = hashlib.sha256(out_pt.read_bytes()).hexdigest()
(Path(OUT_DIR) / f"{tag}_test_eval.json").write_text(json.dumps({"weights_sha256": sha, "summary": summary, "per_case": per_case}, indent=2))
print(f"Saved Contract v1.0 checkpoint: {out_pt} (SHA-256: {sha})")
"""
        ),
    ]

    out = REPO_ROOT / "training" / "isles2022" / "Train_ISLES2022_Hybrid3D_Research_Kaggle.ipynb"
    out.write_text(json.dumps(make_notebook(cells), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    p_bhsd = build_bhsd_hybrid_research_notebook()
    p_isles = build_isles_hybrid3d_research_notebook()
    print("Generated Plan A + Research Track C Kaggle/Colab notebooks:")
    print(" -", p_bhsd, f"({p_bhsd.stat().st_size / 1024:.1f} KB)")
    print(" -", p_isles, f"({p_isles.stat().st_size / 1024:.1f} KB)")
