"""Generate ready-to-run Kaggle / Google Colab Jupyter notebooks for ISLES-2022 and BHSD+Grad-CAM."""

from __future__ import annotations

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


def build_isles_notebook() -> Path:
    arch_src = (REPO_ROOT / "services" / "model-service" / "model_service" / "arch.py").read_text(encoding="utf-8")
    prep_src = (REPO_ROOT / "services" / "model-service" / "model_service" / "preprocess.py").read_text(encoding="utf-8")
    split_json = (REPO_ROOT / "training" / "isles2022" / "split_v1.json").read_text(encoding="utf-8")

    cells = [
        md_cell(
            """
# NeuroStroke AI — التدريب الفخم لنموذج تجزئة السكتة الدماغية (`ISLES-2022` 3D ResUNet + MC Dropout)

هذا الـ Notebook جاهز للتشغيل الفوري على **Kaggle GPU (P100 / T4×2 المجاني)** أو **Google Colab** لتدريب نموذج تجزئة ثلاثي الأبعاد متوافق **100%** مع منصة `NeuroStroke AI` (`Contract v1.0`).

### مميزات هذا التدريب:
1. **صفر رفع بيانات على Kaggle:** أضف فقط Dataset `orvile/isles-2022-brain-stoke-dataset` من قائمة **Add Input** في Kaggle!
2. **صفر تسرب بيانات (Leak-Free Patient Split):** يستخدم التقسيم الثابت على مستوى المريض (`175 train / 25 val / 50 held-out test` — نفس `split_v1.json` الموثق بالبصمة).
3. **تجربتان للمقارنة العلمية (Ablation Study للمناقشة):**
   - **Experiment A (Baseline):** قناتان `["DWI", "ADC"]`.
   - **Experiment B (Multi-Modal):** ثلاث قنوات `["DWI", "ADC", "FLAIR"]` (مع إعادة محاذاة `FLAIR` تلقائيًا إلى شبكة `DWI` عبر مصفوفة `affine`!).
4. **معايرة حقيقية + عدم يقين حقيقي (`TrustMap`):** يضبط `Temperature Scaling T*` على مجموعة التحقق ويُفعّل `3D MC Dropout` الحقيقي وقت الاستدلال.
5. **تصدير مباشر جاهز للمنصة:** يُنتج ملف **`isles2022_resunet3d.pt`** و**`isles2022_resunet3d.model_card.json`** — نزّلهما وضعهما في مجلد `data/models/` لتعمل المنصة فورًا!

> **Research Use Only — Not for Clinical Diagnosis or Treatment Decisions.**
"""
        ),
        code_cell(
            """
# 1) التحقق من الـ GPU وتثبيت الحزم الناقصة (nibabel جاهز غالبًا على Kaggle/Colab)
!pip -q install nibabel scipy
import torch, os, json, glob, hashlib, time, random
import numpy as np
print("PyTorch:", torch.__version__, "| CUDA:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0), "| VRAM:", round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1), "GB")
"""
        ),
        code_cell(
            """
# 2) إعدادات التجربة (غيّر SEQUENCES إلى ["DWI", "ADC", "FLAIR"] لمقارنة الـ Ablation!)
SEQUENCES = ["DWI", "ADC"]          # أو ["DWI", "ADC", "FLAIR"]
EPOCHS = 120                        # 100-150 epoch على Kaggle P100/T4 (~35-50 دقيقة)
BASE_CHANNELS = 32                  # 32 لـ GPU 16GB (أقوى بكثير من 16!)
BATCH_SIZE = 2
PATCHES_PER_SUBJECT = 6
PATCH_SIZE = (64, 64, 48)
TARGET_SPACING = (2.0, 2.0, 2.0)
LR = 1e-3
SEED = 20261028
OUTPUT_DIR = "./neurostroke_export"
os.makedirs(OUTPUT_DIR, exist_ok=True)
"""
        ),
        code_cell(
            """
# 3) الاكتشاف التلقائي لبيانات ISLES-2022 على Kaggle أو Google Colab
from pathlib import Path

def locate_isles_root() -> Path:
    candidates = [
        Path("/kaggle/input/isles-2022-brain-stoke-dataset"),
        Path("/kaggle/input/datasets/orvile/isles-2022-brain-stoke-dataset"),
        Path("/content/ISLES-2022"),
        Path("./ISLES-2022"),
    ]
    for base in candidates:
        if base.exists():
            # Find directory containing derivatives/
            for deriv in base.rglob("derivatives"):
                if deriv.is_dir():
                    return deriv.parent
    raise FileNotFoundError(
        "ISLES-2022 not found. On Kaggle click '+ Add Input' and add 'orvile/isles-2022-brain-stoke-dataset'."
    )

ISLES_ROOT = locate_isles_root()
print("Found ISLES-2022 root:", ISLES_ROOT)

def discover_subjects(root: Path) -> dict:
    inv = {}
    deriv = root / "derivatives"
    for sub_dir in sorted(deriv.glob("sub-strokecase*")):
        sid = sub_dir.name
        msk = next(sub_dir.rglob("*_msk.nii*"), None)
        dwi_dir = root / sid / "ses-0001" / "dwi"
        anat_dir = root / sid / "ses-0001" / "anat"
        dwi = next(dwi_dir.rglob("*dwi*.nii*"), None) if dwi_dir.exists() else None
        adc = next(dwi_dir.rglob("*adc*.nii*"), None) if dwi_dir.exists() else None
        flair = next(anat_dir.rglob("*FLAIR*.nii*"), None) if anat_dir.exists() else None
        # Handle Kaggle nested folder naming where .nii is inside a directory of the same name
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
print(f"Discovered {len(INVENTORY)} complete subjects (DWI + ADC + FLAIR + MSK)")
"""
        ),
        code_cell(
            f"""
# 4) تحميل نفس التقسيم الثابت على مستوى المريض (175 train / 25 val / 50 held-out test)
SPLIT_DOC = json.loads(r'''{split_json.strip()}''')
print("Split SHA-256:", SPLIT_DOC["sha256"])
print("Counts:", SPLIT_DOC["counts"])
"""
        ),
        code_cell(
            f"""
# 5) نفس معمارية ResUNet3D ودوال المعالجة الخاصة بخدمة NeuroStroke Model Service (تطابق 100%)
{arch_src.strip()}

{prep_src.replace('from .arch import ResUNet3D', '# ResUNet3D defined above').strip()}
"""
        ),
        code_cell(
            """
# 6) تجهيز الكاش المسبق (يدعم DWI+ADC أو DWI+ADC+FLAIR المحاذاة على شبكة DWI)
import nibabel as nib
from scipy.ndimage import affine_transform, zoom
from scipy.optimize import minimize_scalar
from torch.utils.data import Dataset, DataLoader
import torch.nn as nn

CACHE_DIR = Path("./cache_isles") / ("_".join(s.lower() for s in SEQUENCES))
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def resample_flair_to_dwi(flair_img, dwi_img):
    d2f = np.linalg.inv(np.asarray(flair_img.affine, dtype=np.float64)) @ np.asarray(dwi_img.affine, dtype=np.float64)
    return affine_transform(
        flair_img.get_fdata(dtype=np.float32),
        matrix=d2f[:3, :3], offset=d2f[:3, 3],
        output_shape=dwi_img.shape[:3], order=1, mode="constant", cval=0.0
    ).astype(np.float32)

def prepare_split(sids):
    paths = []
    for idx, sid in enumerate(sids, 1):
        out_f = CACHE_DIR / f"{sid}.npz"
        if not out_f.is_file():
            rec = INVENTORY[sid]
            dwi_img = nib.load(rec["dwi"])
            adc_img = nib.load(rec["adc"])
            msk_img = nib.load(rec["msk"])
            dwi = dwi_img.get_fdata(dtype=np.float32)
            adc = adc_img.get_fdata(dtype=np.float32)
            msk = (msk_img.get_fdata(dtype=np.float32) >= 0.5).astype(np.uint8)
            seq_map = {"DWI": dwi, "ADC": adc}
            if "FLAIR" in SEQUENCES:
                seq_map["FLAIR"] = resample_flair_to_dwi(nib.load(rec["flair"]), dwi_img)
            fg = dwi > 0
            ch = [normalize_channel(seq_map[s], fg) for s in SEQUENCES]
            stacked, prep_aff, _ = resample_to_target_spacing(ch, dwi_img.affine, TARGET_SPACING)
            if stacked.shape[1:] != msk.shape:
                az = [stacked.shape[i + 1] / msk.shape[i] for i in range(3)]
                msk_p = (zoom(msk.astype(np.float32), az, order=0, grid_mode=True, mode="grid-constant") > 0.5).astype(np.uint8)
            else:
                msk_p = msk
            np.savez_compressed(out_f, image=stacked.astype(np.float16), mask=msk_p.astype(np.uint8))
        paths.append(out_f)
        if idx % 50 == 0 or idx == len(sids):
            print(f"  ready {idx}/{len(sids)}")
    return paths

print("Preparing train split (175)...")
train_paths = prepare_split(SPLIT_DOC["splits"]["train"])
print("Preparing val split (25)...")
val_paths = prepare_split(SPLIT_DOC["splits"]["val"])
"""
        ),
        code_cell(
            """
# 7) حلقة التدريب بـ Mixed Precision (AMP) وLesion-Balanced Patch Sampling
class PatchDS(Dataset):
    def __init__(self, paths, patch_size=PATCH_SIZE, patches_per_subject=PATCHES_PER_SUBJECT):
        self.patch_size = patch_size
        self.pps = patches_per_subject
        self.items = []
        for p in paths:
            with np.load(p) as d:
                img = d["image"].astype(np.float32)
                msk = d["mask"].astype(np.uint8)
            self.items.append((img, msk, np.argwhere(msk > 0)))
    def __len__(self): return len(self.items) * self.pps
    def __getitem__(self, idx):
        img, msk, pos = self.items[idx % len(self.items)]
        c, sx, sy, sz = img.shape
        px, py, pz = self.patch_size
        pad_x, pad_y, pad_z = max(0, px - sx), max(0, py - sy), max(0, pz - sz)
        if pad_x or pad_y or pad_z:
            img = np.pad(img, ((0,0),(0,pad_x),(0,pad_y),(0,pad_z)))
            msk = np.pad(msk, ((0,pad_x),(0,pad_y),(0,pad_z)))
            _, sx, sy, sz = img.shape
        if len(pos) > 0 and random.random() < 0.7:
            ctr = pos[random.randrange(len(pos))]
            x0 = max(0, min(int(ctr[0]) - px//2 + random.randint(-px//4, px//4), sx - px))
            y0 = max(0, min(int(ctr[1]) - py//2 + random.randint(-py//4, py//4), sy - py))
            z0 = max(0, min(int(ctr[2]) - pz//2 + random.randint(-pz//4, pz//4), sz - pz))
        else:
            x0, y0, z0 = random.randint(0, sx-px), random.randint(0, sy-py), random.randint(0, sz-pz)
        pi = img[:, x0:x0+px, y0:y0+py, z0:z0+pz].copy()
        pm = msk[x0:x0+px, y0:y0+py, z0:z0+pz].copy()
        for ax in (1, 2, 3):
            if random.random() < 0.5:
                pi = np.flip(pi, axis=ax).copy()
                pm = np.flip(pm, axis=ax-1).copy()
        if random.random() < 0.5:
            fg = np.abs(pi[0]) > 1e-5
            sc = np.random.uniform(0.85, 1.15, size=(c,1,1,1)).astype(np.float32)
            sh = np.random.uniform(-0.1, 0.1, size=(c,1,1,1)).astype(np.float32)
            pi = np.where(fg[None,...], pi * sc + sh, 0.0).astype(np.float32)
        return torch.from_numpy(pi), torch.from_numpy(pm[None,...].astype(np.float32))

class DiceBCELoss(nn.Module):
    def __init__(self, pos_weight=2.5):
        super().__init__()
        self.register_buffer("pw", torch.tensor([pos_weight], dtype=torch.float32))
    def forward(self, logits, y):
        bce = nn.functional.binary_cross_entropy_with_logits(logits, y, pos_weight=self.pw.to(logits.device))
        p = torch.sigmoid(logits)
        inter = (p * y).sum(dim=(1,2,3,4))
        denom = p.sum(dim=(1,2,3,4)) + y.sum(dim=(1,2,3,4))
        dice = 1.0 - ((2.0 * inter + 1.0) / (denom + 1.0)).mean()
        return 0.5 * bce + 0.5 * dice

random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
train_loader = DataLoader(PatchDS(train_paths), batch_size=BATCH_SIZE, shuffle=True, num_workers=2, pin_memory=True)
model = ResUNet3D(in_channels=len(SEQUENCES), out_channels=1, base_channels=BASE_CHANNELS, dropout=0.15).to(device)
criterion = DiceBCELoss(pos_weight=2.5).to(device)
opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOCHS)
scaler = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))

best_dice, best_state, history = -1.0, None, []
for epoch in range(1, EPOCHS + 1):
    model.train(); total = 0.0
    for bx, by in train_loader:
        bx, by = bx.to(device, non_blocking=True), by.to(device, non_blocking=True)
        opt.zero_grad(set_to_none=True)
        with torch.amp.autocast(device_type=device.type, enabled=(device.type == "cuda")):
            loss = criterion(model(bx), by)
        scaler.scale(loss).backward(); scaler.step(opt); scaler.update()
        total += float(loss.item())
    sched.step()
    avg_loss = total / max(1, len(train_loader))
    if epoch % 5 == 0 or epoch == EPOCHS:
        dices = []
        for vp in val_paths:
            with np.load(vp) as d:
                im, gt = d["image"].astype(np.float32), d["mask"].astype(np.uint8)
            pr, _ = sliding_window_inference(model, im, device, PATCH_SIZE, overlap=0.5, mc_passes=1)
            pb = (pr >= 0.5)
            gb = (gt > 0)
            if (pb.sum() + gb.sum()) > 0:
                dices.append(float(2.0 * np.count_nonzero(pb & gb) / (pb.sum() + gb.sum())))
        m_dice = float(np.mean(dices))
        med_dice = float(np.median(dices))
        print(f"Epoch {epoch:03d}/{EPOCHS} | loss={avg_loss:.4f} | val_dice_mean={m_dice:.4f} | val_dice_median={med_dice:.4f}")
        history.append({"epoch": epoch, "loss": round(avg_loss, 4), "val_dice_mean": round(m_dice, 4), "val_dice_median": round(med_dice, 4)})
        if m_dice > best_dice:
            best_dice = m_dice
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

model.load_state_dict(best_state); model.to(device)
print("Best Validation Mean Dice:", round(best_dice, 4))
"""
        ),
        code_cell(
            """
# 8) معايرة درجة الحرارة (Post-hoc Temperature Scaling T*) على التحقق + التقييم المستقل على 50 حالة اختبار محجوبة (Test Split)
from scipy.ndimage import binary_erosion, generate_binary_structure
from scipy.spatial import cKDTree

# Fit T* strictly on validation split
cal_p, cal_y = [], []
for vp in val_paths:
    with np.load(vp) as d:
        im, gt = d["image"].astype(np.float32), d["mask"].astype(np.uint8)
    pr, _ = sliding_window_inference(model, im, device, PATCH_SIZE, overlap=0.5, mc_passes=1)
    fg = np.abs(im[0]) > 1e-5
    if np.any(fg):
        p_fg, y_fg = pr[fg], gt[fg]
        pos, neg = np.where(y_fg > 0)[0], np.where(y_fg == 0)[0]
        rng = np.random.default_rng(42)
        idx = np.concatenate([pos, rng.choice(neg, size=min(len(neg), 15000), replace=False)])
        cal_p.append(p_fg[idx]); cal_y.append(y_fg[idx])
ap = np.clip(np.concatenate(cal_p).astype(np.float64), 1e-6, 1.0 - 1e-6)
ay = (np.concatenate(cal_y) > 0).astype(np.float64)
z_val = np.log(ap / (1.0 - ap))
opt_t = round(float(minimize_scalar(lambda t: float(np.mean(np.maximum(z_val/t, 0) - (z_val/t)*ay + np.log1p(np.exp(-np.abs(z_val/t))))), bounds=(0.2, 4.0), method="bounded").x), 3)
print("Optimal Validation Temperature T* =", opt_t)

# Evaluate on held-out 50-patient TEST split in native acquisition space!
CONN = generate_binary_structure(3, 1)
test_dices, test_hd95, test_vol_err = [], [], []
for idx, sid in enumerate(SPLIT_DOC["splits"]["test"], 1):
    rec = INVENTORY[sid]
    dwi_img, adc_img, msk_img = nib.load(rec["dwi"]), nib.load(rec["adc"]), nib.load(rec["msk"])
    dwi, adc = dwi_img.get_fdata(dtype=np.float32), adc_img.get_fdata(dtype=np.float32)
    gt = (msk_img.get_fdata(dtype=np.float32) >= 0.5).astype(np.uint8)
    seq_map = {"DWI": dwi, "ADC": adc}
    if "FLAIR" in SEQUENCES:
        seq_map["FLAIR"] = resample_flair_to_dwi(nib.load(rec["flair"]), dwi_img)
    fg = dwi > 0
    stacked, prep_aff, _ = resample_to_target_spacing([normalize_channel(seq_map[s], fg) for s in SEQUENCES], dwi_img.affine, TARGET_SPACING)
    pr_p, _ = sliding_window_inference(model, stacked, device, PATCH_SIZE, overlap=0.5, mc_passes=4, temperature=opt_t)
    pr_nat = np.where(fg, invert_probability_to_native(pr_p, prep_aff, dwi.shape, dwi_img.affine), 0.0)
    pb, gb = (pr_nat >= 0.5), (gt > 0)
    vox_ml = abs(np.linalg.det(dwi_img.affine[:3, :3])) / 1000.0
    test_vol_err.append(abs(int(pb.sum()) - int(gb.sum())) * vox_ml)
    if (pb.sum() + gb.sum()) > 0:
        test_dices.append(float(2.0 * np.count_nonzero(pb & gb) / (pb.sum() + gb.sum())))
    if pb.sum() > 0 and gb.sum() > 0:
        ps = nib.affines.apply_affine(dwi_img.affine, np.argwhere(pb & ~binary_erosion(pb, CONN, border_value=0)))
        gs = nib.affines.apply_affine(dwi_img.affine, np.argwhere(gb & ~binary_erosion(gb, CONN, border_value=0)))
        test_hd95.append(float(max(np.percentile(cKDTree(gs).query(ps)[0], 95), np.percentile(cKDTree(ps).query(gs)[0], 95))))
    if idx % 10 == 0:
        print(f"Test evaluated {idx}/50...")

test_summary = {
    "test_dice_mean": round(float(np.mean(test_dices)), 4),
    "test_dice_median": round(float(np.median(test_dices)), 4),
    "test_dice_std": round(float(np.std(test_dices)), 4),
    "test_hd95_median_mm": round(float(np.median(test_hd95)), 2) if test_hd95 else None,
    "test_abs_vol_err_median_ml": round(float(np.median(test_vol_err)), 2),
}
print("HELD-OUT 50-PATIENT TEST RESULTS:", json.dumps(test_summary, indent=2))
"""
        ),
        code_cell(
            """
# 9) تصدير الملفات الجاهزة للاستيراد المباشر إلى منصة NeuroStroke AI (انسخها إلى data/models/)
from datetime import datetime, timezone
weights_path = Path(OUTPUT_DIR) / "isles2022_resunet3d.pt"
ckpt = {
    "state_dict": {k: v.detach().cpu() for k, v in model.state_dict().items()},
    "config": {
        "arch": "ResUNet3D", "in_channels": len(SEQUENCES), "base_channels": BASE_CHANNELS,
        "dropout": 0.15, "required_sequences": list(SEQUENCES),
        "target_spacing": list(TARGET_SPACING), "patch_size": list(PATCH_SIZE),
        "threshold": 0.5, "temperature": opt_t,
    },
    "metadata": {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "training_stage": "full_training",
        "dataset": "ISLES-2022", "split_sha256": SPLIT_DOC["sha256"],
        "epochs": EPOCHS, "best_val_dice": round(best_dice, 4),
        "heldout_test_summary": test_summary,
    },
}
torch.save(ckpt, weights_path)
weights_sha = hashlib.sha256(weights_path.read_bytes()).hexdigest()

card_path = Path(OUTPUT_DIR) / "isles2022_resunet3d.model_card.json"
card_path.write_text(json.dumps({
    "name": f"NeuroStroke ResUNet3D ({'+'.join(SEQUENCES)})",
    "version": "1.0.0",
    "adapter": "http",
    "weights_sha256": weights_sha,
    "weights_bytes": weights_path.stat().st_size,
    "profile": {
        "contract_version": "1.0",
        "required_sequences": list(SEQUENCES),
        "input_array_order": "ijk", "spatial_units": "mm", "output_grid": "source",
        "labels": {"background": 0, "lesion": 1},
        "preprocessing_owner": "service",
        "preprocessing_recipe": f"Foreground-masked 0.5%-99.5% clipped Z-score + cell-centered {list(TARGET_SPACING)} mm resampling ({PREPROCESSING_VERSION}).",
        "postprocessing_recipe": f"Gaussian sliding-window ({list(PATCH_SIZE)}, 50% overlap) + 3D MC Dropout mean temperature-scaled sigmoid (T*={opt_t}) + inverse affine map + 0.5 threshold ({POSTPROCESSING_VERSION}).",
        "probability_semantics": "Mean voxelwise foreground sigmoid probability across MC Dropout passes.",
        "uncertainty_method": "Monte Carlo Dropout 3D (Gal & Ghahramani 2016).",
        "calibration_limitations": "Research Use Only. Temperature calibrated on ISLES-2022 internal validation split only.",
    },
    "environment": {"torch": torch.__version__, "numpy": np.__version__, "nibabel": nib.__version__},
    "metadata": ckpt["metadata"],
    "history": history,
}, indent=2), encoding="utf-8")

print("EXPORTED SUCCESSFULLY!")
print("1) Weights:", weights_path, "| SHA-256:", weights_sha)
print("2) Model Card:", card_path)
print("Drop both files into data/models/ on your machine and restart model-service!")
"""
        ),
    ]

    out = REPO_ROOT / "training" / "isles2022" / "Train_ISLES2022_Kaggle_Colab.ipynb"
    out.write_text(json.dumps(make_notebook(cells), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def build_bhsd_notebook() -> Path:
    bhsd_src = (REPO_ROOT / "training" / "bhsd" / "train_bhsd_gradcam.py").read_text(encoding="utf-8")
    cells = [
        md_cell(
            """
# NeuroStroke AI — تصنيف 5 أنواع نزف دماغي (`BHSD` CT) + خرائط تفسير `Grad-CAM`

هذا الـ Notebook يغطي شروط المشرف الإضافية **(تصنيف 3+ فئات تشخيصية + `Grad-CAM` + تحقق مكاني ضد الأقنعة)** باستخدام مجموعة **`BHSD`** (5 أنواع نزف داخل الجمجمة):
1. `epidural` (فوق الجافية)
2. `intraparenchymal` (داخل نسيج الدماغ)
3. `intraventricular` (داخل البطينات)
4. `subarachnoid` (تحت العنكبوتية)
5. `subdural` (تحت الجافية)

### أبرز المزايا العلمية:
- **ترميز CT طبي بـ 3 نوافذ (`Brain [40,80]` + `Subdural [75,215]` + `Bone [600,2800]`):** المعيار السريري العالمي لتصنيف النزف الدماغي.
- **Transfer Learning نظيف (`DenseNet121` من ImageNet):** دقة عالية وتدريب سريع (~5 دقائق على Kaggle/Colab GPU) وبلا أي تسرب بيانات.
- **تقسيم صارم على مستوى الحجم (`Volume-Grouped Split`):** يمنع وجود شرائح من نفس فحص الـ CT في التدريب والاختبار معًا.
- **تقييم كمّي لخرائط `Grad-CAM`:** يحسب معدل إصابة **Pointing Game** ونسبة الطاقة الحرارية داخل قناع النزف الحقيقي (لإثبات أن النموذج ينظر فعلاً إلى النزف لا إلى خلفية الصورة!).
"""
        ),
        code_cell(
            """
# 1) رفع/تحديد مسار أرشيف BHSD (`label_192.zip`) وملف القائمة المدقّقة (`single_class_slices.csv`)
!pip -q install nibabel matplotlib
from pathlib import Path

# عدّل المسارين حسب موقع رفع الملفات على Kaggle أو Google Colab
ZIP_PATH = Path("/kaggle/input/bhsd-stroke/label_192.zip")
CSV_PATH = Path("/kaggle/input/bhsd-stroke/single_class_slices.csv")

# بديل محلي / Colab
if not ZIP_PATH.exists():
    ZIP_PATH = Path("./label_192.zip")
if not CSV_PATH.exists():
    CSV_PATH = Path("./single_class_slices.csv")
print("ZIP exists:", ZIP_PATH.exists(), "| CSV exists:", CSV_PATH.exists())
"""
        ),
        code_cell(
            f"""
# 2) كتابة وتشغيل خط التدريب + تقييم Grad-CAM الكامل
from pathlib import Path
Path("train_bhsd_gradcam.py").write_text(r'''{bhsd_src.strip()}''', encoding="utf-8")
print("Wrote train_bhsd_gradcam.py")
"""
        ),
        code_cell(
            """
# 3) تشغيل التدريب والتقييم (25 Epoch على GPU تستغرق ~3-5 دقائق)
!python train_bhsd_gradcam.py --zip-path "{ZIP_PATH}" --csv-path "{CSV_PATH}" --epochs 25 --batch-size 16 --output ./bhsd_densenet121_5class.pt
"""
        ),
        code_cell(
            """
# 4) عرض بصري لخرائط Grad-CAM مقارنةً بقناع النزف الحقيقي (جاهز للعرض في المناقشة!)
import json, torch, numpy as np
import matplotlib.pyplot as plt
import torchvision.models as tv_models
import torch.nn as nn
from train_bhsd_gradcam import CLASS_NAMES, BhsdSliceDataset, DenseNetGradCAM, build_volume_grouped_split

ckpt = torch.load("./bhsd_densenet121_5class.pt", map_location="cpu", weights_only=True)
model = tv_models.densenet121(weights=None)
model.classifier = nn.Sequential(nn.Dropout(0.25), nn.Linear(model.classifier.in_features, len(CLASS_NAMES)))
model.load_state_dict(ckpt["state_dict"])
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
model.to(device).eval()

splits = build_volume_grouped_split(CSV_PATH)
test_ds = BhsdSliceDataset(splits["test"], Path("bhsd_cache"), augment=False)
cam_tool = DenseNetGradCAM(model, model.features.denseblock4)

fig, axes = plt.subplots(3, 3, figsize=(11, 11))
for row_i in range(3):
    x, y, msk = test_ds[row_i * max(1, len(test_ds)//4)]
    cam, pred, conf = cam_tool.generate(x[None].to(device))
    brain_img = np.clip(x[0].numpy() * 0.229 + 0.485, 0, 1)
    axes[row_i, 0].imshow(brain_img, cmap="gray"); axes[row_i, 0].set_title(f"CT Brain | GT: {CLASS_NAMES[y]}")
    axes[row_i, 1].imshow(brain_img, cmap="gray"); axes[row_i, 1].imshow(msk.numpy(), cmap="Reds", alpha=0.45); axes[row_i, 1].set_title("Expert Mask")
    axes[row_i, 2].imshow(brain_img, cmap="gray"); axes[row_i, 2].imshow(cam, cmap="jet", alpha=0.45); axes[row_i, 2].set_title(f"Grad-CAM | Pred: {CLASS_NAMES[pred]} ({conf:.2f})")
    for ax in axes[row_i]: ax.axis("off")
cam_tool.close()
plt.tight_layout()
plt.savefig("bhsd_gradcam_showcase.png", dpi=180)
plt.show()
"""
        ),
    ]
    out = REPO_ROOT / "training" / "bhsd" / "Train_BHSD_5Class_GradCAM_Kaggle_Colab.ipynb"
    out.write_text(json.dumps(make_notebook(cells), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    p1 = build_isles_notebook()
    p2 = build_bhsd_notebook()
    print("Generated notebooks:")
    print(" -", p1)
    print(" -", p2)
