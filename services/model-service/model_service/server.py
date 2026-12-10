"""NeuroStroke AI — Model Inference HTTP Service (Contract v1.0)."""

from __future__ import annotations

import base64
import hashlib
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
import torch
import torch.nn.functional as F
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .arch import ResUNet3D, build_segmentation_model
from .hybrid_ct import (
    BHSD_CLASS_NAMES,
    BHSD_CLASS_NAMES_AR,
    HybridStrokeNet,
    compute_hybrid_gradcam,
    ct_25d_five_channel,
    ct_three_window_rgb,
    normalize_ct_tensor,
    predict_with_tta,
    render_gradcam_overlay_png_base64,
)
from .preprocess import (
    POSTPROCESSING_VERSION,
    PREPROCESSING_VERSION,
    dump_nifti_gz,
    invert_probability_to_native,
    load_nifti_bytes,
    normalize_channel,
    resample_to_target_spacing,
    sliding_window_inference,
)

CONTRACT_VERSION = "1.0"
SequenceName = Literal["DWI", "ADC", "FLAIR"]
Checksum = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ModelProfile(StrictModel):
    contract_version: Literal["1.0"] = CONTRACT_VERSION
    required_sequences: list[SequenceName] = Field(min_length=1, max_length=3)
    input_array_order: Literal["ijk"] = "ijk"
    spatial_units: Literal["mm"] = "mm"
    output_grid: Literal["source"] = "source"
    labels: dict[str, int]
    preprocessing_owner: Literal["service", "none"] = "service"
    preprocessing_recipe: str
    postprocessing_recipe: str
    probability_semantics: str | None = None
    uncertainty_method: str | None = None
    calibration_limitations: str | None = None


class ServiceGeometry(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    shape: list[int] = Field(min_length=3, max_length=3)
    spacing: list[float] = Field(min_length=3, max_length=3)
    affine: list[list[float]] = Field(min_length=4, max_length=4)
    orientation: str = Field(min_length=3, max_length=3)
    units: Literal["mm"]


class ServiceSequence(StrictModel):
    nii_gz_base64: str = Field(min_length=1)
    geometry: ServiceGeometry


class ServiceInput(StrictModel):
    contract_version: Literal["1.0"]
    study_id: str
    job_id: str
    model_version_id: str
    weights_sha256: Checksum
    profile: ModelProfile
    input_sha256: dict[SequenceName, Checksum]
    sequences: dict[SequenceName, ServiceSequence]


class LoadedRuntime:
    def __init__(self) -> None:
        self.model: ResUNet3D | None = None
        self.weights_sha256: str | None = None
        self.weights_path: Path | None = None
        self.device: torch.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.required_sequences: list[str] = ["DWI", "ADC"]
        self.target_spacing: tuple[float, float, float] = (2.0, 2.0, 2.0)
        self.patch_size: tuple[int, int, int] = (64, 64, 48)
        self.threshold: float = 0.5
        self.temperature: float = 1.0
        self.mc_passes: int = int(os.getenv("MODEL_MC_PASSES", "4"))
        self.metadata: dict[str, Any] = {}

    def load(self, weights_path: Path) -> None:
        if not weights_path.is_file():
            raise FileNotFoundError(f"Model weights file not found: {weights_path}")
        raw_bytes = weights_path.read_bytes()
        sha = hashlib.sha256(raw_bytes).hexdigest()
        ckpt = torch.load(weights_path, map_location="cpu", weights_only=True)
        if not isinstance(ckpt, dict) or "state_dict" not in ckpt:
            raise ValueError("Checkpoint must be a dictionary containing 'state_dict' and 'config'")
        cfg = ckpt.get("config", {})
        model = build_segmentation_model(cfg)
        model.load_state_dict(ckpt["state_dict"])
        model.to(self.device)
        model.eval()

        self.model = model
        self.arch_name = str(cfg.get("arch", "ResUNet3D"))
        self.weights_sha256 = sha
        self.weights_path = weights_path
        self.required_sequences = list(cfg.get("required_sequences", ["DWI", "ADC"]))
        ts = cfg.get("target_spacing", [2.0, 2.0, 2.0])
        self.target_spacing = (float(ts[0]), float(ts[1]), float(ts[2]))
        ps = cfg.get("patch_size", [64, 64, 48])
        self.patch_size = (int(ps[0]), int(ps[1]), int(ps[2]))
        self.threshold = float(cfg.get("threshold", 0.5))
        self.temperature = float(cfg.get("temperature", 1.0))
        self.metadata = dict(ckpt.get("metadata", {}))


runtime = LoadedRuntime()


class CTRuntime:
    """Runtime manager for Hybrid CNN+ViT BHSD CT Hemorrhage Classifier + Multi-Branch Grad-CAM."""

    def __init__(self) -> None:
        self.model: HybridStrokeNet | None = None
        self.weights_sha256: str | None = None
        self.weights_path: Path | None = None
        self.device: torch.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.config: dict[str, Any] = {}
        self.metadata: dict[str, Any] = {}

    def load(self, weights_path: Path) -> None:
        if not weights_path.is_file():
            raise FileNotFoundError(f"CT model weights file not found: {weights_path}")
        raw_bytes = weights_path.read_bytes()
        sha = hashlib.sha256(raw_bytes).hexdigest()
        ckpt = torch.load(weights_path, map_location="cpu", weights_only=True)
        if not isinstance(ckpt, dict) or "state_dict" not in ckpt or "config" not in ckpt:
            raise ValueError("CT checkpoint must contain 'state_dict' and 'config'")
        cfg = dict(ckpt["config"])
        model = HybridStrokeNet(
            arch_mode=cfg.get("arch_mode", "hybrid_moe_guided"),
            task_mode=cfg.get("task_mode", "single_class"),
            num_classes=int(cfg.get("num_classes", 5)),
            in_chans=int(cfg.get("in_chans", 3)),
            cnn_backbone=str(cfg.get("cnn_backbone", "convnext_tiny")),
            vit_backbone=str(cfg.get("vit_backbone", "swin_tiny_patch4_window7_224")),
            embed_dim=int(cfg.get("embed_dim", 384)),
            dropout=float(cfg.get("dropout", 0.25)),
            pretrained=False,
            img_size=int(cfg.get("img_size", 224)),
            use_mask_decoder=bool(cfg.get("use_mask_decoder", True)),
        )
        model.load_state_dict(ckpt["state_dict"])
        model.to(self.device)
        model.eval()
        self.model = model
        self.weights_sha256 = sha
        self.weights_path = weights_path
        self.config = cfg
        self.metadata = dict(ckpt.get("metadata", {}))


ct_runtime = CTRuntime()


def _resolve_weights_path() -> Path | None:
    env_path = os.getenv("MODEL_WEIGHTS_PATH", "").strip()
    if env_path:
        return Path(env_path)
    models_dir = Path(__file__).resolve().parents[3] / "data" / "models"
    for candidate in ("isles2022_hybrid_resunet3d_vit.pt", "isles2022_resunet3d.pt"):
        p = models_dir / candidate
        if p.is_file():
            return p
    return None


def _resolve_ct_weights_path() -> Path | None:
    env_path = os.getenv("CT_MODEL_WEIGHTS_PATH", "").strip()
    if env_path:
        return Path(env_path)
    models_dir = Path(__file__).resolve().parents[3] / "data" / "models" / "bhsd_hybrid"
    for candidate in (
        "bhsd_hybrid_moe_guided_multilabel_full.pt",
        "bhsd_hybrid_moe_guided_single_class.pt",
        "bhsd_hybrid_concat_single_class.pt",
    ):
        p = models_dir / candidate
        if p.is_file():
            return p
    return None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    weights_path = _resolve_weights_path()
    if weights_path and weights_path.is_file():
        runtime.load(weights_path)
    ct_path = _resolve_ct_weights_path()
    if ct_path and ct_path.is_file():
        ct_runtime.load(ct_path)
    yield


app = FastAPI(title="NeuroStroke AI — Model Inference Service", version="1.0.0", lifespan=lifespan)


def verify_bearer(authorization: str | None = Header(default=None)) -> None:
    expected = os.getenv("MODEL_SERVICE_TOKEN", "").strip()
    if not expected:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing bearer token")
    supplied = authorization.removeprefix("Bearer ").strip()
    if supplied != expected:
        raise HTTPException(403, "Invalid model service token")


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok" if runtime.model is not None else "unloaded",
        "contract_version": CONTRACT_VERSION,
        "device": str(runtime.device),
        "weights_loaded": runtime.model is not None,
        "arch": getattr(runtime, "arch_name", "ResUNet3D") if runtime.model is not None else None,
        "weights_sha256": runtime.weights_sha256,
        "required_sequences": runtime.required_sequences,
        "target_spacing_mm": list(runtime.target_spacing),
        "patch_size": list(runtime.patch_size),
        "mc_passes": runtime.mc_passes,
        "threshold": runtime.threshold,
        "ct_hybrid_loaded": ct_runtime.model is not None,
        "ct_hybrid_arch": ct_runtime.config.get("arch_mode") if ct_runtime.model is not None else None,
        "ct_hybrid_weights_sha256": ct_runtime.weights_sha256,
        "research_use_only": True,
    }


class CTClassifyInput(StrictModel):
    contract_version: Literal["1.0"] = CONTRACT_VERSION
    study_id: str = "ct-ad-hoc"
    ct_nii_gz_base64: str = Field(min_length=1)
    slice_index: int | None = None
    enable_tta: bool = True
    render_gradcam_png: bool = True


@app.post("/v1/classify-ct", dependencies=[Depends(verify_bearer)])
def classify_ct(payload: CTClassifyInput) -> dict[str, Any]:
    """Hybrid CNN + ViT MoE Hemorrhage Subtype Classifier + Authentic Multi-Branch Grad-CAM."""
    started = time.monotonic()
    if ct_runtime.model is None or not ct_runtime.weights_sha256:
        raise HTTPException(503, "No CT Hybrid CNN+ViT checkpoint is loaded; set CT_MODEL_WEIGHTS_PATH")

    raw_bytes = base64.b64decode(payload.ct_nii_gz_base64, validate=True)
    input_sha = hashlib.sha256(raw_bytes).hexdigest()
    img = load_nifti_bytes(raw_bytes)
    import nibabel as nib

    canonical = nib.as_closest_canonical(img)
    vol = canonical.get_fdata(dtype=np.float32)
    if vol.ndim != 3 or not np.isfinite(vol).all():
        raise HTTPException(422, "CT input must be a finite 3D NIfTI volume")

    depth = int(vol.shape[2])
    s_idx = depth // 2 if payload.slice_index is None else int(payload.slice_index)
    if s_idx < 0 or s_idx >= depth:
        raise HTTPException(422, f"slice_index {s_idx} out of range [0, {depth - 1}]")

    input_mode = str(ct_runtime.config.get("input_mode", "3window"))
    img_size = int(ct_runtime.config.get("img_size", 224))
    temperature = float(ct_runtime.config.get("temperature", 1.0))

    raw_chw = (
        ct_three_window_rgb(vol[:, :, s_idx])
        if input_mode == "3window"
        else ct_25d_five_channel(vol, s_idx)
    )
    resized = F.interpolate(
        torch.from_numpy(raw_chw)[None, ...],
        size=(img_size, img_size),
        mode="bilinear",
        align_corners=False,
    )[0].numpy()

    brain_ch = 0 if resized.shape[0] == 3 else 1
    brain_vis = resized[brain_ch]
    x_norm = torch.from_numpy(normalize_ct_tensor(resized))[None, ...].to(ct_runtime.device)

    out_tta = predict_with_tta(
        ct_runtime.model, x_norm, temperature=temperature, enable_tta=payload.enable_tta
    )
    cal_logits = out_tta["calibrated_logits"]
    task_mode = ct_runtime.model.task_mode
    probs_t = (
        torch.softmax(cal_logits, dim=1)[0]
        if task_mode == "single_class"
        else torch.sigmoid(cal_logits)[0]
    )
    probs_np = probs_t.detach().float().cpu().numpy()
    top_idx = int(np.argmax(probs_np))

    # Extract authentic Multi-Branch Grad-CAM ("مناطق الانتباه")
    cam_info = compute_hybrid_gradcam(
        ct_runtime.model, x_norm, class_idx=top_idx, temperature=temperature
    )
    fused_cam = cam_info["fused_cam"]
    peak_x = cam_info["peak_xy_norm"][0]
    hemisphere_bias = "right_image_side" if peak_x > 0.56 else "left_image_side" if peak_x < 0.44 else "midline"

    def _to_class_dict(arr: np.ndarray | None) -> dict[str, float] | None:
        if arr is None:
            return None
        return {BHSD_CLASS_NAMES[i]: round(float(arr[i]), 4) for i in range(len(BHSD_CLASS_NAMES))}

    disagreement = float(out_tta["disagreement_js"][0].item())
    agreement_status = (
        "conflict_review_required"
        if disagreement >= 0.25
        else "moderate_divergence"
        if disagreement >= 0.12
        else "high_consensus"
    )
    gw = out_tta["gate_weights"][0].detach().float().cpu().numpy()

    prob_map = _to_class_dict(probs_np) or {}
    any_hem = float(np.max(probs_np)) if task_mode == "multilabel_full" else 1.0
    detected_subtypes = (
        [name for name, p in prob_map.items() if p >= 0.5]
        if task_mode == "multilabel_full"
        else [BHSD_CLASS_NAMES[top_idx]]
    )

    warnings: list[str] = []
    if ct_runtime.metadata.get("training_stage") == "smoke_validation":
        warnings.append("Loaded CT Hybrid checkpoint is smoke-trained for verification; train full epochs before reporting accuracy.")
    if agreement_status == "conflict_review_required":
        warnings.append(
            f"High CNN-vs-ViT specialist disagreement (JS={disagreement:.3f}); mandatory expert review advised."
        )

    overlay_b64 = (
        render_gradcam_overlay_png_base64(brain_vis, fused_cam) if payload.render_gradcam_png else None
    )

    return {
        "contract_version": CONTRACT_VERSION,
        "research_use_only": True,
        "study_id": payload.study_id,
        "input_sha256": input_sha,
        "slice_index": s_idx,
        "volume_shape": list(vol.shape),
        "weights_sha256": ct_runtime.weights_sha256,
        "arch_mode": ct_runtime.model.arch_mode,
        "task_mode": task_mode,
        "temperature_T": round(temperature, 4),
        "predicted_class": BHSD_CLASS_NAMES[top_idx],
        "predicted_class_ar": BHSD_CLASS_NAMES_AR[BHSD_CLASS_NAMES[top_idx]],
        "detected_subtypes": detected_subtypes,
        "any_hemorrhage_probability": round(any_hem, 4),
        "probabilities": prob_map,
        "agents": {
            "cnn_specialist_probs": _to_class_dict(cam_info["cnn_probs"]),
            "vit_specialist_probs": _to_class_dict(cam_info["vit_probs"]),
            "moe_gate_weights": {"cnn": round(float(gw[0]), 4), "vit": round(float(gw[1]), 4)},
            "disagreement_js": round(disagreement, 4),
            "agreement_status": agreement_status,
        },
        "gradcam": {
            "method": "Multi-Branch MoE-Weighted Grad-CAM (CNN + ViT)",
            "target_class": BHSD_CLASS_NAMES[top_idx],
            "peak_xy_norm": cam_info["peak_xy_norm"],
            "attention_area_ge_05": cam_info["attention_area_ge_05"],
            "hemisphere_bias": hemisphere_bias,
            "overlay_png_base64": overlay_b64,
        },
        "elapsed_seconds": round(time.monotonic() - started, 4),
        "warnings": warnings,
    }


@app.post("/v1/predict", dependencies=[Depends(verify_bearer)])
def predict(payload: ServiceInput) -> dict[str, Any]:
    started = time.monotonic()
    if runtime.model is None or not runtime.weights_sha256:
        raise HTTPException(503, "No trained model checkpoint is loaded; set MODEL_WEIGHTS_PATH")

    # Fail closed if the caller expects a different weights revision than what is loaded
    if payload.weights_sha256 != runtime.weights_sha256:
        raise HTTPException(
            409,
            f"Loaded weights SHA-256 ({runtime.weights_sha256[:12]}) does not match requested ({payload.weights_sha256[:12]})",
        )

    if list(payload.profile.required_sequences) != runtime.required_sequences:
        raise HTTPException(
            422,
            f"Model expects sequences {runtime.required_sequences}, received {payload.profile.required_sequences}",
        )

    # Decode and verify every sequence byte checksum and grid match
    images = []
    ref_affine: np.ndarray | None = None
    ref_shape: tuple[int, int, int] | None = None
    for seq_name in runtime.required_sequences:
        seq_entry = payload.sequences.get(seq_name)  # type: ignore[arg-type]
        if seq_entry is None:
            raise HTTPException(422, f"Missing required sequence: {seq_name}")
        raw_bytes = base64.b64decode(seq_entry.nii_gz_base64, validate=True)
        digest = hashlib.sha256(raw_bytes).hexdigest()
        if digest != payload.input_sha256.get(seq_name):  # type: ignore[arg-type]
            raise HTTPException(422, f"Input checksum mismatch for {seq_name}")
        img = load_nifti_bytes(raw_bytes)
        data = img.get_fdata(dtype=np.float32)
        if data.ndim != 3 or not np.isfinite(data).all():
            raise HTTPException(422, f"Sequence {seq_name} must be a finite 3D volume")
        if ref_shape is None:
            ref_shape = tuple(int(v) for v in data.shape)
            ref_affine = np.asarray(img.affine, dtype=np.float64)
        else:
            if tuple(int(v) for v in data.shape) != ref_shape or not np.allclose(
                img.affine, ref_affine, atol=1e-4
            ):
                raise HTTPException(422, f"Sequence {seq_name} grid does not match {runtime.required_sequences[0]}")
        images.append(data)

    assert ref_shape is not None and ref_affine is not None

    # 1. Foreground-aware Z-score normalization (use first channel DWI > 0 as brain foreground mask)
    fg_mask = images[0] > 0
    normalized = [normalize_channel(vol, fg_mask) for vol in images]

    # 2. Cell-centered resampling to target isotropic spacing
    stacked, prep_affine, transforms = resample_to_target_spacing(
        normalized, ref_affine, runtime.target_spacing
    )

    # 3. 3D sliding-window inference with MC Dropout
    prob_prep, inf_stats = sliding_window_inference(
        runtime.model,
        stacked,
        device=runtime.device,
        patch_size=runtime.patch_size,
        overlap=0.5,
        mc_passes=runtime.mc_passes,
        temperature=runtime.temperature,
    )

    # 4. Exact inverse transform back to original acquisition voxel grid
    prob_native = invert_probability_to_native(prob_prep, prep_affine, ref_shape, ref_affine)
    # Zero out probabilities outside original nonzero MRI FOV to avoid background edge artifacts
    if np.any(fg_mask):
        prob_native = np.where(fg_mask, prob_native, 0.0).astype(np.float32)
    mask_native = (prob_native >= runtime.threshold).astype(np.uint8)

    mask_gz = dump_nifti_gz(mask_native, ref_affine, np.uint8)
    prob_gz = dump_nifti_gz(prob_native, ref_affine, np.float32)

    transforms.append(
        {
            "op": "sliding_window_mc_inference",
            **inf_stats,
            "threshold": runtime.threshold,
            "elapsed_seconds": round(time.monotonic() - started, 4),
        }
    )
    transforms.append(
        {
            "op": "inverse_map_to_source_grid",
            "output_shape": list(ref_shape),
            "mask_voxels": int(mask_native.sum()),
        }
    )

    warnings: list[str] = []
    if int(mask_native.sum()) == 0:
        warnings.append("Empty binary mask predicted at configured threshold; inspect probability map.")
    if runtime.metadata.get("training_stage") == "smoke_validation":
        warnings.append(
            "Loaded checkpoint is a short smoke-trained model for pipeline verification; run full training before reporting benchmark accuracy."
        )

    include_prob = bool(payload.profile.probability_semantics)
    return {
        "contract_version": CONTRACT_VERSION,
        "study_id": payload.study_id,
        "job_id": payload.job_id,
        "model_version_id": payload.model_version_id,
        "weights_sha256": runtime.weights_sha256,
        "input_sha256": dict(payload.input_sha256),
        "mask_nii_gz_base64": base64.b64encode(mask_gz).decode("ascii"),
        "probability_nii_gz_base64": base64.b64encode(prob_gz).decode("ascii") if include_prob else None,
        "transforms": transforms,
        "preprocessing_version": PREPROCESSING_VERSION,
        "postprocessing_version": POSTPROCESSING_VERSION,
        "warnings": warnings,
    }
