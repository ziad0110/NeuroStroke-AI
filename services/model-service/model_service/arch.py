"""3D Residual U-Net and Hybrid 3D CNN + ViT (Transformer Bottleneck) with MC Dropout for ISLES-2022."""

from __future__ import annotations

from typing import Any

import torch
import torch.nn.functional as F
from torch import nn


class ResidualBlock3D(nn.Module):
    def __init__(self, in_ch: int, out_ch: int, dropout: float = 0.0) -> None:
        super().__init__()
        self.conv1 = nn.Conv3d(in_ch, out_ch, kernel_size=3, padding=1, bias=False)
        self.norm1 = nn.InstanceNorm3d(out_ch, affine=True)
        self.act = nn.LeakyReLU(0.1, inplace=True)
        self.drop = nn.Dropout3d(p=dropout) if dropout > 0 else nn.Identity()
        self.conv2 = nn.Conv3d(out_ch, out_ch, kernel_size=3, padding=1, bias=False)
        self.norm2 = nn.InstanceNorm3d(out_ch, affine=True)
        self.skip = (
            nn.Conv3d(in_ch, out_ch, kernel_size=1, bias=False) if in_ch != out_ch else nn.Identity()
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        residual = self.skip(x)
        h = self.act(self.norm1(self.conv1(x)))
        h = self.drop(h)
        h = self.norm2(self.conv2(h))
        return self.act(h + residual)


def _sincos_pos_embed_3d(
    d: int, h: int, w: int, dim: int, device: torch.device, dtype: torch.dtype
) -> torch.Tensor:
    """Resolution-agnostic 3D sinusoidal positional encoding [1, D*H*W, dim]."""
    dim_part = dim // 6
    if dim_part == 0:
        return torch.zeros((1, d * h * w, dim), device=device, dtype=dtype)
    omega = torch.arange(dim_part, device=device, dtype=torch.float32) / max(1, dim_part)
    omega = 1.0 / (10000.0**omega)

    gz = torch.arange(d, device=device, dtype=torch.float32)
    gy = torch.arange(h, device=device, dtype=torch.float32)
    gx = torch.arange(w, device=device, dtype=torch.float32)
    mz, my, mx = torch.meshgrid(gz, gy, gx, indexing="ij")

    out_z = torch.einsum("n,d->nd", mz.reshape(-1), omega)
    out_y = torch.einsum("n,d->nd", my.reshape(-1), omega)
    out_x = torch.einsum("n,d->nd", mx.reshape(-1), omega)
    pe = torch.cat(
        [out_z.sin(), out_z.cos(), out_y.sin(), out_y.cos(), out_x.sin(), out_x.cos()], dim=-1
    )
    if pe.shape[-1] < dim:
        pe = F.pad(pe, (0, dim - pe.shape[-1]))
    return pe.unsqueeze(0).to(dtype=dtype)


class TransformerBlock3D(nn.Module):
    """Pre-Norm Multi-Head Self-Attention + GELU FFN block for 3D medical bottleneck tokens."""

    def __init__(self, dim: int, num_heads: int = 4, mlp_ratio: float = 2.0, dropout: float = 0.1) -> None:
        super().__init__()
        heads = num_heads
        while dim % heads != 0 and heads > 1:
            heads -= 1
        self.norm1 = nn.LayerNorm(dim)
        self.attn = nn.MultiheadAttention(embed_dim=dim, num_heads=heads, dropout=dropout, batch_first=True)
        self.drop1 = nn.Dropout(dropout)
        self.norm2 = nn.LayerNorm(dim)
        hidden = round(dim * mlp_ratio)
        self.mlp = nn.Sequential(
            nn.Linear(dim, hidden),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden, dim),
            nn.Dropout(dropout),
        )

    def forward(self, tokens: torch.Tensor) -> torch.Tensor:
        h = self.norm1(tokens)
        attn_out, _ = self.attn(h, h, h, need_weights=False)
        tokens = tokens + self.drop1(attn_out)
        tokens = tokens + self.mlp(self.norm2(tokens))
        return tokens


class TransformerBottleneck3D(nn.Module):
    """Global 3D ViT bottleneck fusing cross-hemisphere context with local 3D CNN features."""

    def __init__(self, channels: int, num_layers: int = 2, num_heads: int = 4, dropout: float = 0.15) -> None:
        super().__init__()
        self.blocks = nn.ModuleList(
            [TransformerBlock3D(channels, num_heads=num_heads, mlp_ratio=2.0, dropout=dropout) for _ in range(num_layers)]
        )
        self.norm = nn.LayerNorm(channels)
        # Learnable residual gate initialized near 0.2 so early epochs retain stable CNN inductive bias
        self.gamma = nn.Parameter(torch.tensor(0.2, dtype=torch.float32))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b, c, d, h, w = x.shape
        tokens = x.flatten(2).transpose(1, 2)  # [B, D*H*W, C]
        pe = _sincos_pos_embed_3d(d, h, w, c, x.device, tokens.dtype)
        t = tokens + pe
        for blk in self.blocks:
            t = blk(t)
        t = self.norm(t)
        out = t.transpose(1, 2).contiguous().view(b, c, d, h, w)
        return x + self.gamma * out


class ResUNet3D(nn.Module):
    """Compact 4-stage 3D Residual U-Net designed for 4GB+ GPUs and fast CPU inference.

    Supports both 2-channel (DWI+ADC) and 3-channel (DWI+ADC+FLAIR) inputs, plus genuine
    test-time MC Dropout when `mc_dropout=True` is passed to `predict_probabilities`.
    """

    def __init__(
        self,
        in_channels: int = 2,
        out_channels: int = 1,
        base_channels: int = 24,
        dropout: float = 0.15,
    ) -> None:
        super().__init__()
        c1, c2, c3, c4 = base_channels, base_channels * 2, base_channels * 4, base_channels * 8
        self.in_channels = in_channels
        self.out_channels = out_channels
        self.base_channels = base_channels
        self.dropout = dropout

        self.enc1 = ResidualBlock3D(in_channels, c1, dropout=0.0)
        self.pool1 = nn.MaxPool3d(2)
        self.enc2 = ResidualBlock3D(c1, c2, dropout=dropout * 0.5)
        self.pool2 = nn.MaxPool3d(2)
        self.enc3 = ResidualBlock3D(c2, c3, dropout=dropout)
        self.pool3 = nn.MaxPool3d(2)

        self.bottleneck = ResidualBlock3D(c3, c4, dropout=dropout)

        self.up3 = nn.ConvTranspose3d(c4, c3, kernel_size=2, stride=2)
        self.dec3 = ResidualBlock3D(c3 * 2, c3, dropout=dropout)
        self.up2 = nn.ConvTranspose3d(c3, c2, kernel_size=2, stride=2)
        self.dec2 = ResidualBlock3D(c2 * 2, c2, dropout=dropout * 0.5)
        self.up1 = nn.ConvTranspose3d(c2, c1, kernel_size=2, stride=2)
        self.dec1 = ResidualBlock3D(c1 * 2, c1, dropout=0.0)

        self.head = nn.Conv3d(c1, out_channels, kernel_size=1)

    @staticmethod
    def _match_and_concat(upsampled: torch.Tensor, skip: torch.Tensor) -> torch.Tensor:
        if upsampled.shape[2:] != skip.shape[2:]:
            upsampled = F.interpolate(upsampled, size=skip.shape[2:], mode="trilinear", align_corners=False)
        return torch.cat([upsampled, skip], dim=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        e1 = self.enc1(x)
        e2 = self.enc2(self.pool1(e1))
        e3 = self.enc3(self.pool2(e2))
        b = self.bottleneck(self.pool3(e3))

        d3 = self.dec3(self._match_and_concat(self.up3(b), e3))
        d2 = self.dec2(self._match_and_concat(self.up2(d3), e2))
        d1 = self.dec1(self._match_and_concat(self.up1(d2), e1))
        return self.head(d1)

    def enable_mc_dropout(self) -> None:
        """Keep normalization layers in eval mode while enabling Dropout layers for MC sampling."""
        self.eval()
        for module in self.modules():
            if isinstance(module, (nn.Dropout3d, nn.Dropout)):
                module.train()


class HybridResUNet3DViT(ResUNet3D):
    """Hybrid 3D CNN + Vision Transformer Bottleneck with optional Deep Supervision & MC Dropout.

    Combines local 3D residual convolutions (sharp infarct boundaries) with global 3D multi-head
    self-attention (cross-hemisphere symmetry comparison) while remaining 100% Contract v1.0 compatible.
    """

    def __init__(
        self,
        in_channels: int = 2,
        out_channels: int = 1,
        base_channels: int = 24,
        dropout: float = 0.15,
        transformer_layers: int = 2,
        transformer_heads: int = 4,
        deep_supervision: bool = True,
    ) -> None:
        super().__init__(
            in_channels=in_channels,
            out_channels=out_channels,
            base_channels=base_channels,
            dropout=dropout,
        )
        c2, c3, c4 = base_channels * 2, base_channels * 4, base_channels * 8
        self.transformer_layers = transformer_layers
        self.transformer_heads = transformer_heads
        self.deep_supervision = deep_supervision
        self.vit_bottleneck = TransformerBottleneck3D(
            channels=c4,
            num_layers=transformer_layers,
            num_heads=transformer_heads,
            dropout=dropout,
        )
        self.aux_head2 = nn.Conv3d(c2, out_channels, kernel_size=1) if deep_supervision else None
        self.aux_head3 = nn.Conv3d(c3, out_channels, kernel_size=1) if deep_supervision else None

    def forward_with_deep_supervision(
        self, x: torch.Tensor
    ) -> tuple[torch.Tensor, list[torch.Tensor]]:
        e1 = self.enc1(x)
        e2 = self.enc2(self.pool1(e1))
        e3 = self.enc3(self.pool2(e2))
        b = self.bottleneck(self.pool3(e3))
        b = self.vit_bottleneck(b)

        d3 = self.dec3(self._match_and_concat(self.up3(b), e3))
        d2 = self.dec2(self._match_and_concat(self.up2(d3), e2))
        d1 = self.dec1(self._match_and_concat(self.up1(d2), e1))
        main_logits = self.head(d1)

        aux: list[torch.Tensor] = []
        if self.aux_head2 is not None and self.aux_head3 is not None:
            aux.append(F.interpolate(self.aux_head2(d2), size=x.shape[2:], mode="trilinear", align_corners=False))
            aux.append(F.interpolate(self.aux_head3(d3), size=x.shape[2:], mode="trilinear", align_corners=False))
        return main_logits, aux

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        main_logits, _ = self.forward_with_deep_supervision(x)
        return main_logits


def build_segmentation_model(cfg: dict[str, Any]) -> ResUNet3D:
    """Instantiate ResUNet3D or HybridResUNet3DViT cleanly from checkpoint config."""
    arch = str(cfg.get("arch", "ResUNet3D"))
    in_channels = int(cfg.get("in_channels", 2))
    base_channels = int(cfg.get("base_channels", 24))
    dropout = float(cfg.get("dropout", 0.15))

    if arch == "HybridResUNet3DViT":
        return HybridResUNet3DViT(
            in_channels=in_channels,
            out_channels=1,
            base_channels=base_channels,
            dropout=dropout,
            transformer_layers=int(cfg.get("transformer_layers", 2)),
            transformer_heads=int(cfg.get("transformer_heads", 4)),
            deep_supervision=bool(cfg.get("deep_supervision", True)),
        )
    return ResUNet3D(
        in_channels=in_channels,
        out_channels=1,
        base_channels=base_channels,
        dropout=dropout,
    )
