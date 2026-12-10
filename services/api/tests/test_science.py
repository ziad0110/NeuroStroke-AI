from uuid import uuid4
import numpy as np
import pytest

from app.db import SessionLocal
from app.imaging import gzip_image, synthetic_fixture
from app.models import Membership, User
from app.scientific import (
    agreement,
    compute_temporal_evolution,
    map_mask_to_native,
    preprocess_volume,
    shape_profile,
    simulate_challenge,
)
from app.security import token
from test_integration_contract import wait_job


def test_agreement_empty_anisotropic_surfaces_and_components():
    affine = np.diag([2.0, 3.0, 5.0, 1.0])
    empty = np.zeros((8, 8, 8))
    result = agreement(empty, empty, affine)
    assert result["dice"] is None and result["hd95_mm"] is None
    first, second = empty.copy(), empty.copy()
    first[2, 2, 2] = 1
    second[2, 2, 3] = 1
    result = agreement(first, second, affine)
    assert result["hd95_mm"] == pytest.approx(5.0)
    assert result["dice"] == 0 and result["absolute_volume_difference_ml"] == 0
    first[6, 6, 6] = 1
    first[2, 2, 3] = 1
    result = agreement(first, second, affine)
    assert result["dice"] == pytest.approx(0.5)
    assert result["lesionwise"]["first_components"] == 2
    assert result["lesionwise"]["matched_first_components"] == 1
    assert result["lesionwise"]["reference_component_recall"] == 1
    profile = shape_profile(second, affine)
    assert profile["voxel_face_surface_area_mm2"] == 2 * (6 + 10 + 15)
    assert profile["components"][0]["extent_mm_voxel_axes"] == [2.0, 3.0, 5.0]
    assert profile["components"][0]["centroid_world_mm"] == [4.0, 6.0, 15.0]


def test_evaluation_requires_review_snapshot_and_matching_inputs(signed):
    study = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )
    project = study["project_id"]
    model = next(m for m in signed.get("/api/v1/models").json() if m["adapter"] == "fixture")
    job = signed.post(
        "/api/v1/inference-jobs", json={"study_id": study["id"], "model_version_id": model["id"]}
    )
    assert job.status_code == 202, job.text
    result = wait_job(signed, job.json()["job_id"])
    prediction = signed.get(f"/api/v1/predictions/{result['prediction_id']}").json()
    task = signed.post(
        "/api/v1/annotations", json={"study_id": study["id"], "title": "Independent synthetic reference"}
    ).json()
    version = signed.post(
        f"/api/v1/annotations/{task['id']}/versions",
        data={"expected_revision": 0},
        files={"file": ("mask.nii.gz", gzip_image(synthetic_fixture()["MASK"]))},
    ).json()
    source = signed.post(
        "/api/v1/data-sources",
        json={
            "project_id": project,
            "name": "Evaluation phantom",
            "license_text": "Generated test data",
            "permission_confirmed": True,
        },
    ).json()
    dataset = signed.post(
        "/api/v1/datasets",
        json={
            "project_id": project,
            "name": "Evaluation validation split",
            "source_id": source["id"],
            "required_sequences": ["DWI"],
        },
    ).json()
    signed.post(f"/api/v1/datasets/{dataset['id']}/cases", json={"study_id": study["id"], "split": "val"})
    snapshot = signed.post(f"/api/v1/datasets/{dataset['id']}/snapshots").json()
    payload = {
        "prediction_id": prediction["id"],
        "reference_version_id": version["id"],
        "snapshot_id": snapshot["id"],
        "purpose": "validation",
    }
    assert signed.post("/api/v1/evaluations", json=payload).status_code == 422
    author = signed.get("/api/v1/me").json()["id"]
    signed.post(f"/api/v1/annotation-versions/{version['id']}/submit")
    with SessionLocal() as db:
        reviewer = User(email=uuid4().hex + "@test.invalid", display_name="Metrics reviewer")
        db.add(reviewer)
        db.flush()
        db.add(Membership(project_id=project, user_id=reviewer.id, role="reviewer"))
        db.commit()
        reviewer_id = reviewer.id
    signed.cookies.clear()
    signed.headers["Authorization"] = "Bearer " + token(reviewer_id)
    assert (
        signed.post(
            f"/api/v1/annotation-versions/{version['id']}/reviews",
            json={"decision": "approved", "reason": "Generated reference checked independently"},
        ).status_code
        == 201
    )
    with SessionLocal() as db:
        author_session = db.get(User, author).session_version
    signed.headers["Authorization"] = "Bearer " + token(author, sv=author_session)
    evaluation = signed.post("/api/v1/evaluations", json=payload)
    assert evaluation.status_code == 201, evaluation.text
    assert evaluation.json()["metrics"]["dice"] == 1
    assert evaluation.json()["provenance"]["synthetic_pipeline_check"]
    assert signed.post("/api/v1/evaluations", json={**payload, "purpose": "held_out"}).status_code == 422
    comparison = signed.post(
        "/api/v1/comparisons",
        json={
            "study_id": study["id"],
            "first_asset_id": prediction["mask_asset_id"],
            "second_asset_id": version["mask_asset_id"],
        },
    )
    assert comparison.status_code == 201, comparison.text
    assert comparison.json()["result"]["hd95_mm"] == 0
    assert "access=" not in comparison.text
    profile = signed.get(f"/api/v1/assets/{version['mask_asset_id']}/shape-profile")
    assert profile.status_code == 200
    assert profile.json()["component_count"] == 1


def test_challenge_runs_and_degradation_metrics(signed):
    study = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )
    # Test Rician noise challenge
    rician = signed.post(
        "/api/v1/challenges",
        json={
            "study_id": study["id"],
            "sequence": "DWI",
            "recipe": "rician_noise",
            "parameters": {"sigma_percent": 10.0},
            "seed": 101,
        },
    )
    assert rician.status_code == 201, rician.text
    data = rician.json()
    assert data["sequence"] == "DWI"
    assert data["parameters"]["recipe"] == "rician_noise"
    assert data["parameters"]["psnr_db"] > 0
    assert data["parameters"]["mae"] > 0
    assert data["parameters"]["correlation"] < 1.0
    assert data["input_sha256"] != data["variant_sha256"]
    assert "access=" in data["variant_url"]

    # Test motion ghosting challenge
    motion = signed.post(
        "/api/v1/challenges",
        json={
            "study_id": study["id"],
            "sequence": "DWI",
            "recipe": "motion_ghosting",
            "parameters": {"ghost_intensity": 0.2, "ghost_count": 2},
            "seed": 42,
        },
    )
    assert motion.status_code == 201, motion.text
    assert motion.json()["parameters"]["recipe"] == "motion_ghosting"

    # Test bias field challenge
    bias = signed.post(
        "/api/v1/challenges",
        json={
            "study_id": study["id"],
            "sequence": "FLAIR",
            "recipe": "bias_field",
            "parameters": {"severity": 0.3},
            "seed": 7,
        },
    )
    assert bias.status_code == 201, bias.text

    # Test listing challenges for study
    study_challenges = signed.get(f"/api/v1/studies/{study['id']}/challenges")
    assert study_challenges.status_code == 200
    assert len(study_challenges.json()) >= 3

    # Test challenge detail
    detail = signed.get(f"/api/v1/challenges/{data['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == data["id"]
    assert detail.json()["parameters"]["recipe"] == "rician_noise"

    # Test invalid recipe rejection
    invalid = signed.post(
        "/api/v1/challenges",
        json={
            "study_id": study["id"],
            "sequence": "DWI",
            "recipe": "non_existent_recipe",
            "parameters": {},
        },
    )
    assert invalid.status_code == 422


def test_experiments_and_batch_benchmark_runs(signed):
    study = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )
    project = study["project_id"]
    model = next(m for m in signed.get("/api/v1/models").json() if m["adapter"] == "fixture")

    # Create dataset source, dataset, cases, and snapshot
    source = signed.post(
        "/api/v1/data-sources",
        json={
            "project_id": project,
            "name": "Benchmark evaluation source",
            "license_text": "Scientific research data license",
            "permission_confirmed": True,
        },
    ).json()

    dataset = signed.post(
        "/api/v1/datasets",
        json={
            "project_id": project,
            "name": "Benchmark test dataset",
            "source_id": source["id"],
            "required_sequences": ["DWI"],
        },
    ).json()

    signed.post(f"/api/v1/datasets/{dataset['id']}/cases", json={"study_id": study["id"], "split": "val"})
    snapshot = signed.post(f"/api/v1/datasets/{dataset['id']}/snapshots").json()

    # Create experiment
    exp_res = signed.post(
        "/api/v1/experiments",
        json={
            "name": "Ischemic Lesion Benchmark v1",
            "objective": "Compare model segmentation accuracy on val split",
            "snapshot_id": snapshot["id"],
        },
    )
    assert exp_res.status_code == 201, exp_res.text
    experiment = exp_res.json()
    assert experiment["name"] == "Ischemic Lesion Benchmark v1"
    assert experiment["snapshot_id"] == snapshot["id"]

    # List experiments
    exp_list = signed.get(f"/api/v1/experiments?project_id={project}")
    assert exp_list.status_code == 200
    assert any(e["id"] == experiment["id"] for e in exp_list.json())

    # Run benchmark on val split
    run_res = signed.post(
        f"/api/v1/experiments/{experiment['id']}/runs",
        json={
            "model_version_id": model["id"],
            "split": "val",
            "parameters": {"threshold": 0.5},
        },
    )
    assert run_res.status_code == 201, run_res.text
    run = run_res.json()
    assert run["experiment_id"] == experiment["id"]
    assert run["model_version_id"] == model["id"]
    assert run["status"] == "completed"
    assert run["aggregated_metrics"]["case_count"] == 1
    assert run["aggregated_metrics"]["evaluated_count"] == 1
    assert run["aggregated_metrics"]["dice"]["mean"] == pytest.approx(1.0)
    assert run["aggregated_metrics"]["dice"]["median"] == pytest.approx(1.0)
    assert len(run["case_results"]) == 1
    assert run["case_results"][0]["study_code"] == study["study_code"]
    assert run["case_results"][0]["status"] == "evaluated"
    assert run["case_results"][0]["dice"] == pytest.approx(1.0)

    # Check runs for experiment
    runs = signed.get(f"/api/v1/experiments/{experiment['id']}/runs")
    assert runs.status_code == 200
    assert len(runs.json()) == 1

    # Check run detail
    run_detail = signed.get(f"/api/v1/experiment-runs/{run['id']}")
    assert run_detail.status_code == 200
    assert run_detail.json()["id"] == run["id"]

    # Check leaderboard
    lb = signed.get(f"/api/v1/experiments/leaderboard?snapshot_id={snapshot['id']}&split=val")
    assert lb.status_code == 200
    lb_data = lb.json()
    assert lb_data["snapshot_id"] == snapshot["id"]
    assert len(lb_data["leaderboard"]) >= 1
    assert lb_data["leaderboard"][0]["id"] == run["id"]
    assert lb_data["leaderboard"][0]["aggregated_metrics"]["dice"]["mean"] == pytest.approx(1.0)

    # Test held-out test split requires attestation
    test_run_fail = signed.post(
        f"/api/v1/experiments/{experiment['id']}/runs",
        json={
            "model_version_id": model["id"],
            "split": "test",
            "training_exclusion_confirmed": False,
        },
    )
    assert test_run_fail.status_code == 422


def test_preprocessing_pipeline_and_inverse_transform(signed):
    # 1. Direct algorithm verification
    raw_vol = np.zeros((32, 32, 16), dtype=np.float32)
    raw_vol[8:24, 8:24, 4:12] = 120.0
    raw_aff = np.diag([2.0, 2.0, 3.0, 1.0])
    raw_aff[0, 3] = -30.0
    raw_aff[1, 3] = -30.0
    raw_aff[2, 3] = 5.0

    config = {
        "resample": True,
        "target_spacing": [1.0, 1.0, 1.0],
        "skull_strip": True,
        "intensity_norm": "z_score",
    }
    norm, prep_aff, mask, inv_meta, qc = preprocess_volume(raw_vol, raw_aff, config)
    assert norm.shape == tuple(inv_meta["preprocessed_shape"])
    assert inv_meta["roundtrip_max_corner_error_mm"] < 1e-4
    assert inv_meta["inverse_transform_verified"] is True
    assert mask is not None
    assert qc["brain_mask_voxels"] > 0

    # 2. Test mapping a synthetic mask back to native space
    prep_synthetic_mask = np.zeros(norm.shape, dtype=np.uint8)
    prep_synthetic_mask[20:30, 20:30, 10:15] = 1
    native_mapped = map_mask_to_native(prep_synthetic_mask, inv_meta)
    assert native_mapped.shape == raw_vol.shape
    assert np.all(np.isin(native_mapped, [0, 1]))
    assert native_mapped.sum() > 0

    # 3. Full API endpoint test
    study = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )
    run_res = signed.post(
        f"/api/v1/studies/{study['id']}/preprocessing",
        json={
            "sequence": "DWI",
            "pipeline_name": "Standard DWI Isotropic Resample & Extraction",
            "resample": True,
            "target_spacing": [1.0, 1.0, 1.0],
            "skull_strip": True,
            "intensity_norm": "z_score",
        },
    )
    assert run_res.status_code == 201, run_res.text
    run_data = run_res.json()
    assert run_data["study_id"] == study["id"]
    assert run_data["sequence"] == "DWI"
    assert run_data["status"] == "completed"
    assert run_data["output_asset_id"] is not None
    assert run_data["mask_asset_id"] is not None
    assert run_data["inverse_transform_metadata"]["inverse_transform_verified"] is True
    assert run_data["inverse_transform_metadata"]["roundtrip_max_corner_error_mm"] < 1e-4
    assert run_data["qc_metrics"]["brain_mask_voxels"] > 0

    # 4. List study preprocessing runs
    list_res = signed.get(f"/api/v1/studies/{study['id']}/preprocessing")
    assert list_res.status_code == 200
    assert len(list_res.json()) >= 1
    assert any(r["id"] == run_data["id"] for r in list_res.json())

    # 5. Detail endpoint
    detail_res = signed.get(f"/api/v1/preprocessing/{run_data['id']}")
    assert detail_res.status_code == 200
    assert detail_res.json()["id"] == run_data["id"]
    assert detail_res.json()["output_url"] is not None

    # 6. Inverse map mask endpoint using the brain mask
    map_res = signed.post(
        f"/api/v1/preprocessing/{run_data['id']}/map-mask",
        json={"mask_asset_id": run_data["mask_asset_id"]},
    )
    assert map_res.status_code == 201, map_res.text
    mapped_data = map_res.json()
    assert mapped_data["native_mask_asset_id"] is not None
    assert mapped_data["native_voxel_count"] > 0
    assert mapped_data["inverse_verified"] is True


def test_trustmap_uncertainty_and_calibration(signed):
    # 1. Fetch study
    study = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )

    # 2. Run ensemble / MC perturbation uncertainty TrustMap
    trust_res = signed.post(
        f"/api/v1/studies/{study['id']}/trustmap",
        json={
            "name": "Monte Carlo Lesion Uncertainty & TrustMap",
            "method": "mc_dropout",
            "variance_threshold": 0.04,
            "entropy_threshold": 0.5,
            "num_bins": 10,
        },
    )
    assert trust_res.status_code == 201, trust_res.text
    trust_data = trust_res.json()
    assert trust_data["study_id"] == study["id"]
    assert trust_data["status"] == "completed"
    assert trust_data["probability_asset_id"] is not None
    assert trust_data["uncertainty_asset_id"] is not None
    assert trust_data["probability_url"] is not None
    assert trust_data["uncertainty_url"] is not None

    breakdown = trust_data["compartment_breakdown"]
    assert breakdown["core_volume_ml"] > 0
    assert breakdown["penumbra_boundary_volume_ml"] > 0
    assert breakdown["total_lesion_volume_ml"] >= breakdown["core_volume_ml"]
    assert breakdown["voxel_count_core"] > 0

    # 3. Run temperature scaling & calibration against reference mask
    masks = signed.get(f"/api/v1/studies/{study['id']}/masks").json()
    ref_mask_id = masks[0]["id"] if masks else None

    cal_res = signed.post(
        f"/api/v1/studies/{study['id']}/trustmap",
        json={
            "name": "Calibrated Post-hoc Scaling",
            "method": "temperature_scaling",
            "reference_mask_asset_id": ref_mask_id,
            "num_bins": 10,
            "optimize_temperature": True,
        },
    )
    assert cal_res.status_code == 201, cal_res.text
    cal_data = cal_res.json()
    assert cal_data["temperature"] > 0
    assert cal_data["provenance"]["surrogate_binary_input"] is True
    metrics = cal_data["calibration_metrics"]
    assert metrics["ece"] is not None
    assert metrics["brier_score"] is not None
    assert metrics["surrogate_binary_input"] is True
    assert metrics["is_calibrated"] is False
    assert len(metrics["reliability_diagram"]) == 10

    # 4. List study trustmap runs
    list_res = signed.get(f"/api/v1/studies/{study['id']}/trustmap")
    assert list_res.status_code == 200
    assert len(list_res.json()) >= 2

    # 5. Get detail by ID
    get_res = signed.get(f"/api/v1/trustmap/{cal_data['id']}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == cal_data["id"]

    # 6. Verify viewer manifest reflects active TrustMap and uncertainty
    manifest_res = signed.get(f"/api/v1/studies/{study['id']}/viewer-manifest")
    assert manifest_res.status_code == 200
    manifest = manifest_res.json()
    assert manifest["trustmap"]["available"] is True
    assert manifest["trustmap"]["run_id"] == cal_data["id"]
    assert manifest["trustmap"]["uncertainty_url"] is not None
    assert manifest["probability"] is not None


def test_temporal_lesion_evolution(signed):
    # 1. Fetch baseline and followup studies for PHANTOM-001
    studies = signed.get("/api/v1/study-library", params={"q": "SYN", "limit": 100}).json()["items"]
    t1_study = next(s for s in studies if s["study_code"] == "SYN-001")
    t2_study = next(s for s in studies if s["study_code"] == "SYN-002")
    assert t1_study["subject_code"] == t2_study["subject_code"] == "PHANTOM-001"

    t1_masks = signed.get(f"/api/v1/studies/{t1_study['id']}/masks").json()
    t2_masks = signed.get(f"/api/v1/studies/{t2_study['id']}/masks").json()
    assert len(t1_masks) > 0 and len(t2_masks) > 0
    m1_id = t1_masks[0]["id"]
    m2_id = t2_masks[0]["id"]

    # 2. Query subject studies
    subj_res = signed.get(f"/api/v1/subjects/{t1_study['subject_id']}/studies")
    assert subj_res.status_code == 200
    subj_studies = subj_res.json()
    assert len(subj_studies) >= 2
    codes = [s["study_code"] for s in subj_studies]
    assert "SYN-001" in codes and "SYN-002" in codes

    # 3. Reject same study pairing
    err_res = signed.post(
        "/api/v1/temporal-analyses",
        json={
            "baseline_study_id": t1_study["id"],
            "followup_study_id": t1_study["id"],
            "baseline_mask_asset_id": m1_id,
            "followup_mask_asset_id": m1_id,
        },
    )
    assert err_res.status_code == 422

    # 4. Successfully run temporal lesion evolution
    analysis_res = signed.post(
        "/api/v1/temporal-analyses",
        json={
            "name": "Subacute Lesion Evolution Follow-up (48h)",
            "baseline_study_id": t1_study["id"],
            "followup_study_id": t2_study["id"],
            "baseline_mask_asset_id": m1_id,
            "followup_mask_asset_id": m2_id,
            "time_interval_days": 2.0,
        },
    )
    assert analysis_res.status_code == 201, analysis_res.text
    analysis = analysis_res.json()
    assert analysis["status"] == "completed"
    assert analysis["baseline_study_id"] == t1_study["id"]
    assert analysis["followup_study_id"] == t2_study["id"]
    assert analysis["evolution_map_asset_id"] is not None
    assert analysis["evolution_map_url"] is not None

    metrics = analysis["metrics"]
    assert metrics["baseline_volume_ml"] > 0
    assert metrics["followup_volume_ml"] > 0
    assert metrics["persistent_core_volume_ml"] > 0
    assert metrics["expansion_volume_ml"] >= 0
    assert metrics["time_interval_days"] == 2.0
    assert metrics["growth_rate_ml_per_day"] is not None
    assert metrics["dice_overlap"] is not None
    assert metrics["evolution_trajectory"] in {"expansion", "contraction", "stable"}

    # 5. List analyses
    list_res = signed.get("/api/v1/temporal-analyses", params={"subject_id": t1_study["subject_id"]})
    assert list_res.status_code == 200
    assert any(a["id"] == analysis["id"] for a in list_res.json())

    # 6. Get analysis by ID
    get_res = signed.get(f"/api/v1/temporal-analyses/{analysis['id']}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == analysis["id"]

    # 7. Repeated analyses with unsafe characters or identical default name must not collide
    repeat_res = signed.post(
        "/api/v1/temporal-analyses",
        json={
            "name": "../../Follow-up: 48h / Repeat?",
            "baseline_study_id": t1_study["id"],
            "followup_study_id": t2_study["id"],
            "baseline_mask_asset_id": m1_id,
            "followup_mask_asset_id": m2_id,
            "time_interval_days": 2.0,
        },
    )
    assert repeat_res.status_code == 201, repeat_res.text
    assert repeat_res.json()["evolution_map_asset_id"] == analysis["evolution_map_asset_id"]


def test_kspace_ghosting_geometry_alignment_and_empty_temporal_policy():
    # 1. Verify authentic k-space FFT motion ghosting
    vol = np.zeros((24, 24, 12), dtype=np.float32)
    vol[6:18, 6:18, 3:9] = 100.0
    aff = np.diag([2.0, 2.0, 4.0, 1.0])
    ghosted, metrics = simulate_challenge(
        vol, aff, "motion_ghosting", {"ghost_intensity": 0.25, "ghost_count": 2}, seed=11
    )
    assert metrics["physics_domain"] == "kspace_fft"
    assert np.isfinite(ghosted).all() and ghosted.min() >= 0.0
    assert metrics["mae"] > 0.0 and metrics["correlation"] < 1.0

    # 2. Verify cell-centered resampling origin alignment & roundtrip mask centroid
    norm, prep_aff, brain_mask, inv_meta, _ = preprocess_volume(
        vol,
        aff,
        {"resample": True, "target_spacing": [1.0, 1.0, 2.0], "skull_strip": True, "intensity_norm": "none"},
    )
    assert inv_meta["resampling_grid_mode"] == "cell_centered"
    assert inv_meta["inverse_transform_verified"] is True
    # Origin must shift by 0.5 * (1/z - 1) * spacing so FOV boundaries align exactly
    assert not np.allclose(prep_aff[:3, 3], aff[:3, 3])
    assert brain_mask is not None
    recovered = map_mask_to_native(brain_mask, inv_meta)
    orig_box = (vol > 50.0).astype(np.uint8)
    agree = agreement(recovered, orig_box, aff)
    assert agree["dice"] == pytest.approx(1.0)
    # World-space centroids of native box and recovered box must coincide with zero half-voxel drift
    orig_profile = shape_profile(orig_box, aff)
    rec_profile = shape_profile(recovered, aff)
    assert rec_profile["components"][0]["centroid_world_mm"] == pytest.approx(
        orig_profile["components"][0]["centroid_world_mm"], abs=1e-4
    )

    # 3. Verify empty temporal policy consistency and world-space resampling
    empty = np.zeros((10, 10, 10), dtype=np.uint8)
    _, empty_metrics = compute_temporal_evolution(empty, empty, np.eye(4), np.eye(4))
    assert empty_metrics["dice_overlap"] is None
    assert empty_metrics["jaccard_overlap"] is None

    t1_mask = np.zeros((16, 16, 8), dtype=np.uint8)
    t1_mask[4:12, 4:12, 2:6] = 1
    t2_mask = np.zeros((32, 32, 16), dtype=np.uint8)
    t2_mask[8:24, 8:24, 4:12] = 1
    aff_t1 = np.diag([2.0, 2.0, 2.0, 1.0])
    aff_t2 = np.diag([1.0, 1.0, 1.0, 1.0])
    aff_t2[:3, 3] = [-0.5, -0.5, -0.5]
    with pytest.raises(ValueError):
        compute_temporal_evolution(t1_mask, t2_mask, aff_t1, aff_t2, allow_world_resampling=False)
    _, resampled_metrics = compute_temporal_evolution(
        t1_mask, t2_mask, aff_t1, aff_t2, allow_world_resampling=True
    )
    assert resampled_metrics["resampled_to_baseline_grid"] is True
    assert resampled_metrics["dice_overlap"] == pytest.approx(1.0)


def test_challenge_robustness_and_async_experiments(signed):
    import time

    study = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )
    project = study["project_id"]
    models = signed.get("/api/v1/models").json()
    fixture_model = next(m for m in models if m["adapter"] == "fixture")
    mock_model = next(m for m in models if m["adapter"] == "mock")

    # Create a challenge variant
    ch = signed.post(
        "/api/v1/challenges",
        json={
            "study_id": study["id"],
            "sequence": "DWI",
            "recipe": "motion_ghosting",
            "parameters": {"ghost_intensity": 0.2, "ghost_count": 2},
            "seed": 77,
        },
    ).json()
    assert ch["parameters"]["physics_domain"] == "kspace_fft"

    # Mock adapter must be rejected for robustness evaluation
    mock_eval = signed.post(
        f"/api/v1/challenges/{ch['id']}/evaluate",
        json={"model_version_id": mock_model["id"]},
    )
    assert mock_eval.status_code == 422

    # Fixture adapter succeeds with explicit synthetic disclaimer
    rob_res = signed.post(
        f"/api/v1/challenges/{ch['id']}/evaluate",
        json={"model_version_id": fixture_model["id"]},
    )
    assert rob_res.status_code == 201, rob_res.text
    rob = rob_res.json()["robustness"]
    assert rob["is_synthetic_adapter"] is True
    assert rob["perturbed_mask_asset_id"] is not None
    assert rob["perturbed_vs_reference"]["dice"] == pytest.approx(1.0)

    # Async batch experiment run reaches completion cleanly
    source = signed.post(
        "/api/v1/data-sources",
        json={
            "project_id": project,
            "name": "Async Benchmark Source",
            "license_text": "Synthetic test license",
            "permission_confirmed": True,
        },
    ).json()
    dataset = signed.post(
        "/api/v1/datasets",
        json={
            "project_id": project,
            "name": "Async Benchmark Dataset",
            "source_id": source["id"],
            "required_sequences": ["DWI"],
        },
    ).json()
    signed.post(f"/api/v1/datasets/{dataset['id']}/cases", json={"study_id": study["id"], "split": "val"})
    snapshot = signed.post(f"/api/v1/datasets/{dataset['id']}/snapshots").json()
    exp = signed.post(
        "/api/v1/experiments",
        json={"name": "Async Batch Eval", "snapshot_id": snapshot["id"]},
    ).json()

    run_start = signed.post(
        f"/api/v1/experiments/{exp['id']}/runs",
        json={"model_version_id": fixture_model["id"], "split": "val", "async_mode": True},
    )
    assert run_start.status_code == 201, run_start.text
    run_id = run_start.json()["id"]
    final_run = run_start.json()
    for _ in range(40):
        if final_run["status"] in {"completed", "failed"}:
            break
        time.sleep(0.2)
        final_run = signed.get(f"/api/v1/experiment-runs/{run_id}").json()
    assert final_run["status"] == "completed"
    assert final_run["provenance"]["execution_mode"] == "async"
    assert final_run["provenance"]["synthetic_self_reference_check"] is True
    assert final_run["aggregated_metrics"]["dice"]["mean"] == pytest.approx(1.0)


def test_neuro_symbolic_ontology_and_rre90(signed):
    study = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )
    # Read-only GET endpoint works without mutations
    base = signed.get(f"/api/v1/studies/{study['id']}/neuro-symbolic")
    assert base.status_code == 200, base.text
    bdata = base.json()
    assert bdata["research_use_only"] is True
    assert bdata["exact_date_prediction_possible"] is False
    assert any(c["ontology"] == "SNOMED-CT" for c in bdata["ontology_concepts"])
    assert any(r["rule_id"] == "NS-ATL-00" for r in bdata["symbolic_rules"])
    assert bdata["rre90"]["risk_tier"] == "low"

    # Clinical factors raise RRE-90 score deterministically into high risk stratum
    high = signed.post(
        f"/api/v1/studies/{study['id']}/neuro-symbolic",
        json={
            "recent_tia_or_stroke_1m": True,
            "stroke_etiology": "large_artery_atherosclerosis",
            "multiple_vascular_circulations": True,
            "infarcts_different_ages": True,
        },
    )
    assert high.status_code == 200, high.text
    hdata = high.json()
    assert hdata["rre90"]["score"] >= 5
    assert hdata["rre90"]["risk_tier"] == "high"
