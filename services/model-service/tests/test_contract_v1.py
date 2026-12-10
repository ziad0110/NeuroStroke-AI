"""Contract v1.0 compliance tests for NeuroStroke AI model inference service."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path

import numpy as np
import torch
from fastapi.testclient import TestClient

from model_service.arch import HybridResUNet3DViT, ResUNet3D
from model_service.hybrid_ct import BHSD_CLASS_NAMES, HybridStrokeNet
from model_service.preprocess import dump_nifti_gz, load_nifti_bytes
from model_service.server import app, ct_runtime, runtime


def _make_dummy_checkpoint(path: Path) -> str:
    torch.manual_seed(42)
    model = ResUNet3D(in_channels=2, out_channels=1, base_channels=8, dropout=0.15)
    ckpt = {
        "state_dict": model.state_dict(),
        "config": {
            "arch": "ResUNet3D",
            "in_channels": 2,
            "base_channels": 8,
            "dropout": 0.15,
            "required_sequences": ["DWI", "ADC"],
            "target_spacing": [2.0, 2.0, 2.0],
            "patch_size": [32, 32, 32],
            "threshold": 0.5,
            "temperature": 1.0,
        },
        "metadata": {"training_stage": "unit_test"},
    }
    torch.save(ckpt, path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_health_and_predict_contract_v1(tmp_path: Path, monkeypatch):
    ckpt_path = tmp_path / "test_model.pt"
    weights_sha = _make_dummy_checkpoint(ckpt_path)
    runtime.load(ckpt_path)
    runtime.mc_passes = 2
    monkeypatch.setenv("MODEL_SERVICE_TOKEN", "secret-test-token")

    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    h = health.json()
    assert h["status"] == "ok"
    assert h["weights_sha256"] == weights_sha
    assert h["required_sequences"] == ["DWI", "ADC"]

    # Build a realistic 3D volume with non-2mm spacing to test resampling + exact inverse mapping
    affine = np.diag([1.5, 1.5, 3.0, 1.0])
    affine[:3, 3] = [-20.0, -20.0, -10.0]
    dwi = np.zeros((24, 24, 14), dtype=np.float32)
    dwi[4:20, 4:20, 3:11] = 80.0
    dwi[9:14, 9:14, 5:8] = 220.0
    adc = np.where(dwi > 0, 100.0, 0.0).astype(np.float32)
    adc[9:14, 9:14, 5:8] = 40.0

    dwi_bytes = dump_nifti_gz(dwi, affine, np.float32)
    adc_bytes = dump_nifti_gz(adc, affine, np.float32)
    dwi_sha = hashlib.sha256(dwi_bytes).hexdigest()
    adc_sha = hashlib.sha256(adc_bytes).hexdigest()

    geom = {
        "shape": [24, 24, 14],
        "spacing": [1.5, 1.5, 3.0],
        "affine": affine.tolist(),
        "orientation": "RAS",
        "units": "mm",
    }
    payload = {
        "contract_version": "1.0",
        "study_id": "study-123",
        "job_id": "job-456",
        "model_version_id": "mv-789",
        "weights_sha256": weights_sha,
        "profile": {
            "contract_version": "1.0",
            "required_sequences": ["DWI", "ADC"],
            "input_array_order": "ijk",
            "spatial_units": "mm",
            "output_grid": "source",
            "labels": {"background": 0, "lesion": 1},
            "preprocessing_owner": "service",
            "preprocessing_recipe": "Percentile-clipped Z-score over DWI>0 foreground + 2mm cell-centered isotropic resample",
            "postprocessing_recipe": "Gaussian sliding-window MC Dropout mean sigmoid + inverse affine map + 0.5 threshold",
            "probability_semantics": "Mean voxelwise foreground sigmoid probability across MC Dropout forward passes",
            "uncertainty_method": "Monte Carlo Dropout 3D (Gal & Ghahramani 2016)",
            "calibration_limitations": "Research Use Only; uncalibrated outside ISLES-2022 validation cohort.",
        },
        "input_sha256": {"DWI": dwi_sha, "ADC": adc_sha},
        "sequences": {
            "DWI": {"nii_gz_base64": base64.b64encode(dwi_bytes).decode("ascii"), "geometry": geom},
            "ADC": {"nii_gz_base64": base64.b64encode(adc_bytes).decode("ascii"), "geometry": geom},
        },
    }

    # Unauthorized request must fail closed
    assert client.post("/v1/predict", json=payload).status_code == 401

    # Wrong weights checksum must fail with 409
    bad_weights = {**payload, "weights_sha256": "0" * 64}
    assert (
        client.post(
            "/v1/predict", json=bad_weights, headers={"Authorization": "Bearer secret-test-token"}
        ).status_code
        == 409
    )

    # Valid contract request succeeds and returns exact native grid
    res = client.post(
        "/v1/predict", json=payload, headers={"Authorization": "Bearer secret-test-token"}
    )
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["contract_version"] == "1.0"
    assert out["study_id"] == "study-123"
    assert out["job_id"] == "job-456"
    assert out["weights_sha256"] == weights_sha
    assert out["input_sha256"] == {"DWI": dwi_sha, "ADC": adc_sha}

    mask_img = load_nifti_bytes(base64.b64decode(out["mask_nii_gz_base64"]))
    prob_img = load_nifti_bytes(base64.b64decode(out["probability_nii_gz_base64"]))
    assert mask_img.shape == (24, 24, 14)
    assert prob_img.shape == (24, 24, 14)
    assert np.allclose(mask_img.affine, affine, atol=1e-4)
    assert np.allclose(prob_img.affine, affine, atol=1e-4)

    mask_arr = mask_img.get_fdata()
    prob_arr = prob_img.get_fdata()
    assert np.isin(mask_arr, [0, 1]).all()
    assert np.isfinite(prob_arr).all() and prob_arr.min() >= 0.0 and prob_arr.max() <= 1.0


def test_hybrid_resunet3d_vit_and_ct_moe_gradcam_endpoints(tmp_path: Path, monkeypatch):
    # 1. Verify HybridResUNet3DViT loads seamlessly into Contract v1.0 /v1/predict
    torch.manual_seed(7)
    hybrid3d = HybridResUNet3DViT(
        in_channels=2,
        out_channels=1,
        base_channels=8,
        dropout=0.15,
        transformer_layers=1,
        transformer_heads=4,
        deep_supervision=True,
    )
    h3d_path = tmp_path / "hybrid3d.pt"
    torch.save(
        {
            "state_dict": hybrid3d.state_dict(),
            "config": {
                "arch": "HybridResUNet3DViT",
                "in_channels": 2,
                "base_channels": 8,
                "dropout": 0.15,
                "transformer_layers": 1,
                "transformer_heads": 4,
                "deep_supervision": True,
                "required_sequences": ["DWI", "ADC"],
                "target_spacing": [2.0, 2.0, 2.0],
                "patch_size": [32, 32, 32],
                "threshold": 0.5,
                "temperature": 1.0,
            },
            "metadata": {"training_stage": "unit_test"},
        },
        h3d_path,
    )
    runtime.load(h3d_path)
    runtime.mc_passes = 2

    # 2. Verify Hybrid CNN+ViT MoE CT endpoint (/v1/classify-ct) + authentic Multi-Branch Grad-CAM
    ct_model = HybridStrokeNet(
        arch_mode="hybrid_moe_guided",
        task_mode="multilabel_full",
        num_classes=5,
        in_chans=3,
        cnn_backbone="resnet18",
        vit_backbone="vit_tiny_patch16_224",
        embed_dim=64,
        dropout=0.1,
        pretrained=False,
        img_size=224,
        use_mask_decoder=True,
    )
    ct_path = tmp_path / "bhsd_ct_hybrid.pt"
    torch.save(
        {
            "state_dict": ct_model.state_dict(),
            "config": {**ct_model.get_config(), "input_mode": "3window", "temperature": 1.0},
            "metadata": {"training_stage": "unit_test"},
        },
        ct_path,
    )
    ct_runtime.load(ct_path)
    monkeypatch.delenv("MODEL_SERVICE_TOKEN", raising=False)

    client = TestClient(app)
    health = client.get("/health").json()
    assert health["arch"] == "HybridResUNet3DViT"
    assert health["ct_hybrid_loaded"] is True
    assert health["ct_hybrid_arch"] == "hybrid_moe_guided"

    # Synthetic 3D CT volume in Hounsfield Units
    ct_vol = np.full((64, 64, 12), -1000.0, dtype=np.float32)
    ct_vol[10:54, 10:54, 2:10] = 35.0
    ct_vol[22:32, 22:32, 5:7] = 75.0  # bright acute blood HU
    ct_gz = dump_nifti_gz(ct_vol, np.diag([1.0, 1.0, 5.0, 1.0]), np.float32)

    res = client.post(
        "/v1/classify-ct",
        json={
            "contract_version": "1.0",
            "study_id": "ct-unit-01",
            "ct_nii_gz_base64": base64.b64encode(ct_gz).decode("ascii"),
            "slice_index": 6,
            "enable_tta": True,
            "render_gradcam_png": True,
        },
    )
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["research_use_only"] is True
    assert out["predicted_class"] in BHSD_CLASS_NAMES
    assert set(out["probabilities"].keys()) == set(BHSD_CLASS_NAMES)
    assert abs(out["agents"]["moe_gate_weights"]["cnn"] + out["agents"]["moe_gate_weights"]["vit"] - 1.0) < 1e-3
    assert 0.0 <= out["agents"]["disagreement_js"] <= 1.0
    assert out["gradcam"]["overlay_png_base64"] is not None
    assert len(base64.b64decode(out["gradcam"]["overlay_png_base64"])) > 100
