from uuid import uuid4
import numpy as np
import pytest

from app.db import SessionLocal
from app.imaging import gzip_image, synthetic_fixture
from app.models import Membership, User
from app.scientific import agreement, shape_profile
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

