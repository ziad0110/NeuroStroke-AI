"""Hybrid CNN + ViT (Confidence-Gated MoE + Mask-Guided Grad-CAM) for BHSD CT Hemorrhage Analysis.

Supports all 4 ablation / research modes from a single reproducible module shared between
training scripts, Kaggle/Colab notebooks, and the HTTP model inference service:
  1. `cnn_only`          : Pure CNN local specialist (ConvNeXt-Tiny / DenseNet121).
  2. `vit_only`          : Pure Vision Transformer global specialist (Swin-Tiny / ViT-Small).
  3. `hybrid_concat`     : Supervisor baseline — CNN + ViT feature concatenation (+) -> FC.
  4. `hybrid_moe_guided` : Flagship Plan A + Research Track C — Dual CNN + ViT specialists,
                           entropy-aware Confidence-Gated MoE fusion (+), branch-disagreement
                           uncertainty (JS-divergence), Mask-Guided auxiliary attention decoder,
                           and Multi-Branch Grad-CAM ("مناطق الانتباه").
"""

from __future__ import annotations

import base64
import io
import math
from typing import Any, Literal

import numpy as np
import timm
import torch
import torch.nn.functional as F
from PIL import Image
from torch import nn

BHSD_CLASS_NAMES = [
    "epidural",          # label 1 -> idx 0 (EDH)
    "intraparenchymal",  # label 2 -> idx 1 (IPH)
    "intraventricular",  # label 3 -> idx 2 (IVH)
    "subarachnoid",      # label 4 -> idx 3 (SAH)
    "subdural",          # label 5 -> idx 4 (SDH)
]

BHSD_CLASS_NAMES_AR = {
    "epidural": "نزف فوق الجافية (EDH)",
    "intraparenchymal": "نزف داخل نسيج الدماغ (IPH)",
    "intraventricular": "نزف داخل البطينات (IVH)",
    "subarachnoid": "نزف تحت العنكبوتية (SAH)",
    "subdural": "نزف تحت الجافية (SDH)",
}

CT_WINDOWS: list[tuple[float, float]] = [
    (40.0, 80.0),     # Brain parenchyma window
    (75.0, 215.0),    # Subdural / acute blood window
    (600.0, 2800.0),  # Soft tissue / bone skull interface window
]

IMAGENET_MEAN_3 = np.array([0.485, 0.456, 0.406], dtype=np.float32)[:, None, None]
IMAGENET_STD_3 = np.array([0.229, 0.224, 0.225], dtype=np.float32)[:, None, None]

ArchMode = Literal["cnn_only", "vit_only", "hybrid_concat", "hybrid_moe_guided"]
TaskMode = Literal["single_class", "multilabel_full"]
InputMode = Literal["3window", "25d_5ch"]


def ct_window_channel(slice_hu: np.ndarray, level: float, width: float) -> np.ndarray:
    low = level - width / 2.0
    high = level + width / 2.0
    clipped = np.clip(slice_hu.astype(np.float32), low, high)
    return ((clipped - low) / max(width, 1e-6)).astype(np.float32)


def ct_three_window_rgb(slice_hu: np.ndarray) -> np.ndarray:
    """Encode raw CT Hounsfield Units into 3 radiological windows in [0, 1] with shape [3, H, W]."""
    return np.stack([ct_window_channel(slice_hu, l, w) for l, w in CT_WINDOWS], axis=0).astype(
        np.float32
    )


def ct_25d_five_channel(vol_ras: np.ndarray, slice_idx: int) -> np.ndarray:
    """Encode 2.5D slice context [5, H, W]: (z-1 brain, z brain, z subdural, z bone, z+1 brain)."""
    depth = vol_ras.shape[2]
    z_prev = max(0, slice_idx - 1)
    z_next = min(depth - 1, slice_idx + 1)
    c_prev = ct_window_channel(vol_ras[:, :, z_prev], 40.0, 80.0)
    c_mid = ct_three_window_rgb(vol_ras[:, :, slice_idx])
    c_next = ct_window_channel(vol_ras[:, :, z_next], 40.0, 80.0)
    return np.concatenate([c_prev[None, ...], c_mid, c_next[None, ...]], axis=0).astype(np.float32)


def normalize_ct_tensor(arr_chw: np.ndarray) -> np.ndarray:
    """Normalize [3, H, W] with ImageNet stats or [5, H, W] with matched per-channel stats."""
    c = arr_chw.shape[0]
    if c == 3:
        return ((arr_chw - IMAGENET_MEAN_3) / IMAGENET_STD_3).astype(np.float32)
    mean = np.array([0.485, 0.485, 0.456, 0.406, 0.485], dtype=np.float32)[:c, None, None]
    std = np.array([0.229, 0.229, 0.224, 0.225, 0.229], dtype=np.float32)[:c, None, None]
    return ((arr_chw - mean) / std).astype(np.float32)


def _to_nchw_spatial(feat: torch.Tensor) -> torch.Tensor:
    """Convert any timm backbone feature output (NCHW, NHWC, or token sequence [B, N, C]) to NCHW."""
    if feat.ndim == 4:
        # Heuristic: Swin outputs NHWC [B, H, W, C] where C >> H, W
        if feat.shape[-1] > feat.shape[1] and feat.shape[1] == feat.shape[2]:
            return feat.permute(0, 3, 1, 2).contiguous()
        return feat
    if feat.ndim == 3:
        b, n, c = feat.shape
        # Drop CLS/distillation prefix tokens if N is not a perfect square
        side = math.isqrt(n)
        if side * side != n:
            side = math.isqrt(n - 1)
            if side * side == n - 1:
                feat = feat[:, 1:, :]
            else:
                side = math.isqrt(n - 2)
                feat = feat[:, n - side * side :, :]
        return feat.transpose(1, 2).contiguous().view(b, c, side, side)
    raise ValueError(f"Unsupported feature tensor shape: {tuple(feat.shape)}")


def _compute_entropy_normalized(logits: torch.Tensor, task_mode: TaskMode) -> torch.Tensor:
    """Normalized predictive entropy in [0, 1] per sample [B, 1] (computed in fp32 for AMP safety)."""
    z = logits.float()
    eps = 1e-6
    if task_mode == "single_class":
        probs = torch.softmax(z, dim=-1).clamp(eps, 1.0 - eps)
        ent = -(probs * probs.log()).sum(dim=-1, keepdim=True)
        return ent / math.log(max(2, z.shape[-1]))
    probs = torch.sigmoid(z).clamp(eps, 1.0 - eps)
    bin_ent = -(probs * probs.log() + (1.0 - probs) * (1.0 - probs).log())
    return (bin_ent / math.log(2.0)).mean(dim=-1, keepdim=True)


def _js_divergence(logits_a: torch.Tensor, logits_b: torch.Tensor, task_mode: TaskMode) -> torch.Tensor:
    """Jensen-Shannon divergence in [0, 1] measuring CNN vs ViT specialist disagreement [B] (fp32)."""
    za = logits_a.float()
    zb = logits_b.float()
    eps = 1e-6
    if task_mode == "single_class":
        p = torch.softmax(za, dim=-1).clamp(eps, 1.0)
        q = torch.softmax(zb, dim=-1).clamp(eps, 1.0)
        m = 0.5 * (p + q)
        kl_pm = (p * (p.log() - m.log())).sum(dim=-1)
        kl_qm = (q * (q.log() - m.log())).sum(dim=-1)
        return (0.5 * (kl_pm + kl_qm) / math.log(2.0)).clamp(0.0, 1.0)
    p = torch.sigmoid(za).clamp(eps, 1.0 - eps)
    q = torch.sigmoid(zb).clamp(eps, 1.0 - eps)
    m = 0.5 * (p + q)
    js_per_cls = 0.5 * (
        p * (p.log() - m.log())
        + (1.0 - p) * ((1.0 - p).log() - (1.0 - m).log())
        + q * (q.log() - m.log())
        + (1.0 - q) * ((1.0 - q).log() - (1.0 - m).log())
    ) / math.log(2.0)
    return js_per_cls.mean(dim=-1).clamp(0.0, 1.0)


class MaskGuidedAuxDecoder(nn.Module):
    """Lightweight auxiliary spatial decoder supervised by BHSD pixel masks to sharpen Grad-CAM."""

    def __init__(self, in_channels: int, mid_channels: int = 128) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(in_channels, mid_channels, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(mid_channels),
            nn.GELU(),
            nn.Upsample(scale_factor=2, mode="bilinear", align_corners=False),
            nn.Conv2d(mid_channels, mid_channels // 2, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(mid_channels // 2),
            nn.GELU(),
            nn.Upsample(scale_factor=2, mode="bilinear", align_corners=False),
            nn.Conv2d(mid_channels // 2, 32, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(32),
            nn.GELU(),
            nn.Conv2d(32, 1, kernel_size=1),
        )

    def forward(self, x: torch.Tensor, target_hw: tuple[int, int]) -> torch.Tensor:
        out = self.net(x)
        if out.shape[2:] != target_hw:
            out = F.interpolate(out, size=target_hw, mode="bilinear", align_corners=False)
        return out


class HybridStrokeNet(nn.Module):
    """Unified CNN / ViT / Hybrid Concat / Confidence-Gated MoE + Mask-Guided network."""

    def __init__(
        self,
        arch_mode: ArchMode = "hybrid_moe_guided",
        task_mode: TaskMode = "single_class",
        num_classes: int = 5,
        in_chans: int = 3,
        cnn_backbone: str = "convnext_tiny",
        vit_backbone: str = "swin_tiny_patch4_window7_224",
        embed_dim: int = 384,
        dropout: float = 0.25,
        pretrained: bool = True,
        img_size: int = 224,
        use_mask_decoder: bool = True,
    ) -> None:
        super().__init__()
        self.arch_mode: ArchMode = arch_mode
        self.task_mode: TaskMode = task_mode
        self.num_classes = num_classes
        self.in_chans = in_chans
        self.cnn_backbone_name = cnn_backbone
        self.vit_backbone_name = vit_backbone
        self.embed_dim = embed_dim
        self.dropout = dropout
        self.img_size = img_size
        self.use_mask_decoder = use_mask_decoder

        self.use_cnn = arch_mode in ("cnn_only", "hybrid_concat", "hybrid_moe_guided")
        self.use_vit = arch_mode in ("vit_only", "hybrid_concat", "hybrid_moe_guided")

        self.cnn: nn.Module | None = None
        self.vit: nn.Module | None = None
        self.cnn_dim = 0
        self.vit_dim = 0

        if self.use_cnn:
            self.cnn = timm.create_model(
                cnn_backbone,
                pretrained=pretrained,
                num_classes=0,
                in_chans=in_chans,
                global_pool="",
            )
            self.cnn_dim = int(self.cnn.num_features)
            self.cnn_proj = nn.Sequential(
                nn.LayerNorm(self.cnn_dim),
                nn.Linear(self.cnn_dim, embed_dim),
                nn.GELU(),
                nn.Dropout(dropout),
            )
            self.cnn_head = nn.Linear(embed_dim, num_classes)

        if self.use_vit:
            vit_kwargs: dict[str, Any] = {
                "pretrained": pretrained,
                "num_classes": 0,
                "in_chans": in_chans,
                "global_pool": "",
            }
            try:
                self.vit = timm.create_model(vit_backbone, img_size=img_size, **vit_kwargs)
            except TypeError:
                self.vit = timm.create_model(vit_backbone, **vit_kwargs)
            self.vit_dim = int(self.vit.num_features)
            self.vit_proj = nn.Sequential(
                nn.LayerNorm(self.vit_dim),
                nn.Linear(self.vit_dim, embed_dim),
                nn.GELU(),
                nn.Dropout(dropout),
            )
            self.vit_head = nn.Linear(embed_dim, num_classes)

        if arch_mode == "hybrid_concat":
            # Direct supervisor baseline: Concat(f_cnn, f_vit) -> FC
            self.fc_fusion = nn.Sequential(
                nn.LayerNorm(embed_dim * 2),
                nn.Dropout(dropout),
                nn.Linear(embed_dim * 2, embed_dim),
                nn.GELU(),
                nn.Dropout(dropout * 0.5),
                nn.Linear(embed_dim, num_classes),
            )
        elif arch_mode == "hybrid_moe_guided":
            # Confidence-Gated MoE Arbiter: weighs CNN vs ViT using features + predictive entropies
            self.moe_gate = nn.Sequential(
                nn.Linear(embed_dim * 4 + 2, 128),
                nn.GELU(),
                nn.Dropout(dropout * 0.5),
                nn.Linear(128, 2),
            )
            self.fc_fusion = nn.Sequential(
                nn.LayerNorm(embed_dim * 3),
                nn.Dropout(dropout),
                nn.Linear(embed_dim * 3, embed_dim),
                nn.GELU(),
                nn.Dropout(dropout * 0.5),
                nn.Linear(embed_dim, num_classes),
            )

        self.mask_decoder: MaskGuidedAuxDecoder | None = None
        if use_mask_decoder:
            spatial_in = (self.cnn_dim if self.use_cnn else 0) + (self.vit_dim if self.use_vit else 0)
            self.mask_decoder = MaskGuidedAuxDecoder(spatial_in, mid_channels=128)

        # Cached spatial maps for native Grad-CAM extraction without fragile layer-name strings
        self._last_cnn_map: torch.Tensor | None = None
        self._last_vit_map: torch.Tensor | None = None

    def _extract_cnn(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        assert self.cnn is not None
        fmap = _to_nchw_spatial(self.cnn.forward_features(x))
        if fmap.requires_grad:
            fmap.retain_grad()
        self._last_cnn_map = fmap
        pooled = fmap.mean(dim=(2, 3))
        return fmap, self.cnn_proj(pooled)

    def _extract_vit(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        assert self.vit is not None
        fmap = _to_nchw_spatial(self.vit.forward_features(x))
        if fmap.requires_grad:
            fmap.retain_grad()
        self._last_vit_map = fmap
        pooled = fmap.mean(dim=(2, 3))
        return fmap, self.vit_proj(pooled)

    def forward(self, x: torch.Tensor) -> dict[str, torch.Tensor]:
        self._last_cnn_map = None
        self._last_vit_map = None
        target_hw = (x.shape[2], x.shape[3])

        cnn_map: torch.Tensor | None = None
        vit_map: torch.Tensor | None = None
        z_cnn: torch.Tensor | None = None
        z_vit: torch.Tensor | None = None
        cnn_logits: torch.Tensor | None = None
        vit_logits: torch.Tensor | None = None

        if self.use_cnn:
            cnn_map, z_cnn = self._extract_cnn(x)
            cnn_logits = self.cnn_head(z_cnn)

        if self.use_vit:
            vit_map, z_vit = self._extract_vit(x)
            vit_logits = self.vit_head(z_vit)

        out: dict[str, torch.Tensor] = {}

        if self.arch_mode == "cnn_only":
            assert cnn_logits is not None
            out["logits"] = cnn_logits
            out["cnn_logits"] = cnn_logits
            out["gate_weights"] = torch.tensor([[1.0, 0.0]], device=x.device).expand(x.shape[0], -1)
            out["disagreement_js"] = torch.zeros(x.shape[0], device=x.device)
        elif self.arch_mode == "vit_only":
            assert vit_logits is not None
            out["logits"] = vit_logits
            out["vit_logits"] = vit_logits
            out["gate_weights"] = torch.tensor([[0.0, 1.0]], device=x.device).expand(x.shape[0], -1)
            out["disagreement_js"] = torch.zeros(x.shape[0], device=x.device)
        elif self.arch_mode == "hybrid_concat":
            assert z_cnn is not None and z_vit is not None and cnn_logits is not None and vit_logits is not None
            fused = torch.cat([z_cnn, z_vit], dim=-1)
            out["logits"] = self.fc_fusion(fused)
            out["cnn_logits"] = cnn_logits
            out["vit_logits"] = vit_logits
            out["gate_weights"] = torch.tensor([[0.5, 0.5]], device=x.device).expand(x.shape[0], -1)
            out["disagreement_js"] = _js_divergence(cnn_logits.detach(), vit_logits.detach(), self.task_mode)
        else:  # hybrid_moe_guided
            assert z_cnn is not None and z_vit is not None and cnn_logits is not None and vit_logits is not None
            ent_cnn = _compute_entropy_normalized(cnn_logits.detach(), self.task_mode)
            ent_vit = _compute_entropy_normalized(vit_logits.detach(), self.task_mode)
            interaction = z_cnn * z_vit
            diff = torch.abs(z_cnn - z_vit)
            gate_in = torch.cat([z_cnn, z_vit, interaction, diff, ent_cnn, ent_vit], dim=-1)
            # Soft-bounded MoE gate in [0.20, 0.80] prevents specialist branch collapse while adapting per slice
            raw_gate = torch.softmax(self.moe_gate(gate_in), dim=-1)
            gate_weights = 0.20 + 0.60 * raw_gate  # [B, 2] -> (w_cnn, w_vit), sums strictly to 1.0
            w_cnn = gate_weights[:, 0:1]
            w_vit = gate_weights[:, 1:2]

            fused_feat = torch.cat([w_cnn * z_cnn, w_vit * z_vit, interaction], dim=-1)
            fused_logits = self.fc_fusion(fused_feat)
            # Residual calibrated specialist blend keeps branch heads aligned and stabilizes gradients
            specialist_blend = w_cnn * cnn_logits + w_vit * vit_logits
            out["logits"] = 0.75 * fused_logits + 0.25 * specialist_blend
            out["cnn_logits"] = cnn_logits
            out["vit_logits"] = vit_logits
            out["gate_weights"] = gate_weights
            out["disagreement_js"] = _js_divergence(cnn_logits.detach(), vit_logits.detach(), self.task_mode)

        if self.mask_decoder is not None:
            spatial_parts: list[torch.Tensor] = []
            if cnn_map is not None:
                spatial_parts.append(cnn_map)
            if vit_map is not None:
                if spatial_parts and vit_map.shape[2:] != spatial_parts[0].shape[2:]:
                    vit_aligned = F.interpolate(
                        vit_map, size=spatial_parts[0].shape[2:], mode="bilinear", align_corners=False
                    )
                else:
                    vit_aligned = vit_map
                spatial_parts.append(vit_aligned)
            spatial_cat = torch.cat(spatial_parts, dim=1) if len(spatial_parts) > 1 else spatial_parts[0]
            out["aux_mask_logits"] = self.mask_decoder(spatial_cat, target_hw)

        return out

    def get_config(self) -> dict[str, Any]:
        return {
            "arch_mode": self.arch_mode,
            "task_mode": self.task_mode,
            "num_classes": self.num_classes,
            "in_chans": self.in_chans,
            "cnn_backbone": self.cnn_backbone_name,
            "vit_backbone": self.vit_backbone_name,
            "embed_dim": self.embed_dim,
            "dropout": self.dropout,
            "img_size": self.img_size,
            "use_mask_decoder": self.use_mask_decoder,
        }


def compute_hybrid_gradcam(
    model: HybridStrokeNet,
    x: torch.Tensor,
    class_idx: int | None = None,
    temperature: float = 1.0,
) -> dict[str, Any]:
    """Extract authentic CNN, ViT, and MoE-Fused Grad-CAM heatmaps ('مناطق الانتباه') in pure PyTorch."""
    model.eval()
    x_in = x.detach().clone().requires_grad_(True)
    out = model(x_in)
    logits = out["logits"] / max(0.05, float(temperature))

    if model.task_mode == "single_class":
        probs = torch.softmax(logits, dim=1)[0]
    else:
        probs = torch.sigmoid(logits)[0]

    target_cls = int(torch.argmax(probs).item()) if class_idx is None else int(class_idx)
    model.zero_grad(set_to_none=True)
    out["logits"][0, target_cls].backward(retain_graph=False)

    h, w = x_in.shape[2], x_in.shape[3]

    def _cam_from_fmap(fmap: torch.Tensor | None) -> np.ndarray | None:
        if fmap is None or fmap.grad is None:
            return None
        weights = fmap.grad.detach().mean(dim=(2, 3), keepdim=True)
        cam = F.relu((weights * fmap.detach()).sum(dim=1, keepdim=True))
        cam = F.interpolate(cam, size=(h, w), mode="bilinear", align_corners=False)[0, 0]
        arr = cam.cpu().numpy().astype(np.float32)
        mx = float(arr.max())
        if mx > 1e-8:
            arr = arr / mx
        return arr

    cam_cnn = _cam_from_fmap(model._last_cnn_map)
    cam_vit = _cam_from_fmap(model._last_vit_map)
    gw = out["gate_weights"][0].detach().cpu().numpy()
    w_cnn, w_vit = float(gw[0]), float(gw[1])

    if cam_cnn is not None and cam_vit is not None:
        fused_cam = w_cnn * cam_cnn + w_vit * cam_vit
    elif cam_cnn is not None:
        fused_cam = cam_cnn.copy()
    elif cam_vit is not None:
        fused_cam = cam_vit.copy()
    else:
        fused_cam = np.zeros((h, w), dtype=np.float32)

    mx = float(fused_cam.max())
    if mx > 1e-8:
        fused_cam = fused_cam / mx

    aux_mask_prob = None
    if "aux_mask_logits" in out:
        aux_mask_prob = torch.sigmoid(out["aux_mask_logits"][0, 0]).detach().cpu().numpy().astype(np.float32)

    probs_np = probs.detach().cpu().numpy().astype(np.float32)
    cnn_probs_np = None
    vit_probs_np = None
    if "cnn_logits" in out:
        t = out["cnn_logits"] / max(0.05, float(temperature))
        cnn_probs_np = (
            torch.softmax(t, dim=1)[0] if model.task_mode == "single_class" else torch.sigmoid(t)[0]
        ).detach().cpu().numpy().astype(np.float32)
    if "vit_logits" in out:
        t = out["vit_logits"] / max(0.05, float(temperature))
        vit_probs_np = (
            torch.softmax(t, dim=1)[0] if model.task_mode == "single_class" else torch.sigmoid(t)[0]
        ).detach().cpu().numpy().astype(np.float32)

    peak_y, peak_x = np.unravel_index(int(np.argmax(fused_cam)), fused_cam.shape)
    return {
        "target_class_idx": target_cls,
        "target_class_name": BHSD_CLASS_NAMES[target_cls] if target_cls < len(BHSD_CLASS_NAMES) else str(target_cls),
        "probs": probs_np,
        "cnn_probs": cnn_probs_np,
        "vit_probs": vit_probs_np,
        "gate_weights": {"cnn": round(w_cnn, 4), "vit": round(w_vit, 4)},
        "disagreement_js": round(float(out["disagreement_js"][0].item()), 4),
        "fused_cam": fused_cam,
        "cnn_cam": cam_cnn,
        "vit_cam": cam_vit,
        "aux_mask_prob": aux_mask_prob,
        "peak_xy_norm": [round(float(peak_x) / max(1, w - 1), 4), round(float(peak_y) / max(1, h - 1), 4)],
        "attention_area_ge_05": round(float((fused_cam >= 0.5).mean()), 4),
    }


def predict_with_tta(
    model: HybridStrokeNet,
    x: torch.Tensor,
    temperature: float = 1.0,
    enable_tta: bool = True,
) -> dict[str, torch.Tensor]:
    """Run forward pass with optional anatomically valid Test-Time Augmentation (identity + H-flip)."""
    model.eval()
    with torch.inference_mode():
        out_id = model(x)
        if not enable_tta:
            logits = out_id["logits"] / max(0.05, float(temperature))
            out_id["calibrated_logits"] = logits
            return out_id

        x_flip = torch.flip(x, dims=[3])
        out_fl = model(x_flip)
        logits_avg = 0.5 * (out_id["logits"] + out_fl["logits"]) / max(0.05, float(temperature))
        merged = dict(out_id)
        merged["calibrated_logits"] = logits_avg
        merged["gate_weights"] = 0.5 * (out_id["gate_weights"] + out_fl["gate_weights"])
        merged["disagreement_js"] = 0.5 * (out_id["disagreement_js"] + out_fl["disagreement_js"])
        if "cnn_logits" in out_id and "cnn_logits" in out_fl:
            merged["cnn_logits"] = 0.5 * (out_id["cnn_logits"] + out_fl["cnn_logits"]) / max(0.05, float(temperature))
        if "vit_logits" in out_id and "vit_logits" in out_fl:
            merged["vit_logits"] = 0.5 * (out_id["vit_logits"] + out_fl["vit_logits"]) / max(0.05, float(temperature))
        if "aux_mask_logits" in out_id and "aux_mask_logits" in out_fl:
            merged["aux_mask_logits"] = 0.5 * (
                out_id["aux_mask_logits"] + torch.flip(out_fl["aux_mask_logits"], dims=[3])
            )
        return merged


def render_gradcam_overlay_png_base64(
    brain_window_01: np.ndarray,
    heatmap_01: np.ndarray,
    alpha: float = 0.45,
) -> str:
    """Render a clean medical grayscale + warm turbo/jet Grad-CAM overlay as base64 PNG."""
    base = np.clip(brain_window_01, 0.0, 1.0).astype(np.float32)
    hm = np.clip(heatmap_01, 0.0, 1.0).astype(np.float32)
    # Piecewise jet-like colormap without requiring matplotlib in model-service runtime
    r = np.clip(1.5 - np.abs(4.0 * hm - 3.0), 0.0, 1.0)
    g = np.clip(1.5 - np.abs(4.0 * hm - 2.0), 0.0, 1.0)
    b = np.clip(1.5 - np.abs(4.0 * hm - 1.0), 0.0, 1.0)
    heat_rgb = np.stack([r, g, b], axis=-1)
    gray_rgb = np.stack([base, base, base], axis=-1)
    # Weight alpha by heatmap intensity so zero-attention background remains clean grayscale
    eff_alpha = (alpha * np.clip((hm - 0.15) / 0.85, 0.0, 1.0))[..., None]
    blended = np.clip((1.0 - eff_alpha) * gray_rgb + eff_alpha * heat_rgb, 0.0, 1.0)
    img = Image.fromarray((blended * 255.0).astype(np.uint8), mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")
