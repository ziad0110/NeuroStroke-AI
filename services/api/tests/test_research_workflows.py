from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from uuid import uuid4

from sqlalchemy import select

from app.db import SessionLocal
from app.imaging import gzip_image, synthetic_fixture
from app.models import Asset, Membership, User
from app.research_models import AnnotationVersion
from app.security import token


def demo(signed):
    return next(
        study
        for study in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if study["is_demo"]
    )


def new_study(signed, project, subject):
    response = signed.post(
        "/api/v1/studies",
        json={
            "project_id": project,
            "study_code": "WORKFLOW-" + uuid4().hex[:8],
            "subject_code": subject,
            "deidentified_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def upload_dwi(signed, study_id):
    init = signed.post(
        "/api/v1/uploads/init", json={"study_id": study_id, "sequence": "DWI", "filename": "dwi.nii.gz"}
    ).json()
    response = signed.post(
        f"/api/v1/uploads/complete?upload_id={init['upload_id']}",
        files={"file": ("dwi.nii.gz", gzip_image(synthetic_fixture()["DWI"]))},
    )
    assert response.status_code == 200, response.text


def test_subject_split_lock_and_snapshot_checksum(signed):
    project = signed.get("/api/v1/me").json()["projects"][0]["id"]
    subject = "COHORT-" + uuid4().hex[:8]
    first = new_study(signed, project, subject)
    second = new_study(signed, project, subject)
    assert first["subject_id"] == second["subject_id"] and first["subject_id"]
    source = signed.post(
        "/api/v1/data-sources",
        json={
            "project_id": project,
            "name": "Generated test data",
            "public_url": "",
            "license_text": "Synthetic test fixture generated locally",
            "permission_confirmed": True,
        },
    )
    assert source.status_code == 201
    dataset = signed.post(
        "/api/v1/datasets",
        json={
            "project_id": project,
            "name": "Split invariant test",
            "source_id": source.json()["id"],
            "required_sequences": ["DWI"],
        },
    )
    assert dataset.status_code == 201
    ident = dataset.json()["id"]
    assert (
        signed.post(
            f"/api/v1/datasets/{ident}/cases", json={"study_id": first["id"], "split": "train"}
        ).status_code
        == 201
    )
    assert (
        signed.post(
            f"/api/v1/datasets/{ident}/cases", json={"study_id": second["id"], "split": "test"}
        ).status_code
        == 409
    )
    assert (
        signed.post(
            f"/api/v1/datasets/{ident}/cases", json={"study_id": second["id"], "split": "train"}
        ).status_code
        == 201
    )
    assert signed.post(f"/api/v1/datasets/{ident}/snapshots").status_code == 422
    upload_dwi(signed, first["id"])
    upload_dwi(signed, second["id"])
    frozen = signed.post(f"/api/v1/datasets/{ident}/snapshots")
    assert frozen.status_code == 201, frozen.text
    snapshot = signed.get(f"/api/v1/dataset-snapshots/{frozen.json()['id']}").json()
    encoded = json.dumps(
        snapshot["manifest"], sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    assert hashlib.sha256(encoded).hexdigest() == snapshot["sha256"]
    assert {case["split"] for case in snapshot["manifest"]["cases"]} == {"train"}
    assert len(snapshot["manifest"]["cases"]) == 2
    assert "access=" not in encoded.decode()
    assert signed.delete(f"/api/v1/datasets/{ident}/subjects/{first['subject_id']}").status_code == 409
    assert (
        signed.post(
            f"/api/v1/datasets/{ident}/cases", json={"study_id": first["id"], "split": "test"}
        ).status_code
        == 409
    )
    assert signed.post(f"/api/v1/datasets/{ident}/snapshots").json()["id"] == snapshot["id"]


def test_annotation_versions_conflict_submit_and_independent_review(signed):
    study = demo(signed)
    author = signed.get("/api/v1/me").json()["id"]
    original = signed.get(f"/api/v1/studies/{study['id']}/viewer-manifest").json()
    task = signed.post(
        "/api/v1/annotations",
        json={
            "study_id": study["id"],
            "title": "Review fixture mask",
            "initial_mask_asset_id": original["mask"]["id"],
        },
    )
    assert task.status_code == 201, task.text
    ident = task.json()["id"]
    content = gzip_image(synthetic_fixture()["MASK"])
    endpoint = f"/api/v1/annotations/{ident}/versions"
    response = signed.post(
        endpoint,
        data={"expected_revision": 0, "method": "manual", "client_edit_seconds": 12},
        files={"file": ("mask.nii.gz", content)},
    )
    assert response.status_code == 201, response.text
    version = response.json()
    assert version["number"] == 1 and version["status"] == "draft"
    assert (
        signed.post(
            endpoint, data={"expected_revision": 0}, files={"file": ("mask.nii.gz", content)}
        ).status_code
        == 409
    )
    assert signed.post(f"/api/v1/annotation-versions/{version['id']}/submit").status_code == 200
    assert not signed.get(f"/api/v1/annotations/{ident}").json()["can_edit"]
    assert (
        signed.post(
            endpoint, data={"expected_revision": 1}, files={"file": ("mask.nii.gz", content)}
        ).status_code
        == 409
    )
    with SessionLocal() as db:
        member = db.get(Membership, (study["project_id"], author))
        member.role = "admin"
        db.commit()
    try:
        own_review = signed.post(
            f"/api/v1/annotation-versions/{version['id']}/reviews",
            json={"decision": "approved", "reason": "Forbidden self approval"},
        )
        assert own_review.status_code == 403
    finally:
        with SessionLocal() as db:
            db.get(Membership, (study["project_id"], author)).role = "researcher"
            reviewer = User(email=uuid4().hex + "@test.invalid", display_name="Independent reviewer")
            db.add(reviewer)
            db.flush()
            db.add(Membership(project_id=study["project_id"], user_id=reviewer.id, role="reviewer"))
            db.commit()
            reviewer_id = reviewer.id
    signed.cookies.clear()
    signed.headers["Authorization"] = "Bearer " + token(reviewer_id)
    assert signed.get(f"/api/v1/annotations/{ident}").json()["can_review"]
    approved = signed.post(
        f"/api/v1/annotation-versions/{version['id']}/reviews",
        json={"decision": "approved", "reason": "Synthetic geometry matches the reference"},
    )
    assert approved.status_code == 201, approved.text
    assert (
        signed.post(
            f"/api/v1/annotation-versions/{version['id']}/reviews",
            json={"decision": "rejected", "reason": "Cannot overwrite a decision"},
        ).status_code
        == 409
    )
    assert (
        signed.post(
            endpoint, data={"expected_revision": 1}, files={"file": ("mask.nii.gz", content)}
        ).status_code
        == 403
    )
    after = signed.get(f"/api/v1/studies/{study['id']}/viewer-manifest").json()
    assert after["measurement"]["mask_sha256"] == original["measurement"]["mask_sha256"]
    with SessionLocal() as db:
        assert db.get(AnnotationVersion, version["id"]).status == "approved"
        asset = db.get(Asset, version["mask_asset_id"])
        assert asset.purpose == "annotation_mask" and asset.study_id == study["id"]


def test_concurrent_annotation_saves_produce_one_immutable_revision(signed):
    study = demo(signed)
    task = signed.post(
        "/api/v1/annotations", json={"study_id": study["id"], "title": "Concurrent draft test"}
    ).json()
    content = gzip_image(synthetic_fixture()["MASK"])

    def save():
        return signed.post(
            f"/api/v1/annotations/{task['id']}/versions",
            data={"expected_revision": 0},
            files={"file": ("mask.nii.gz", content)},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: save(), range(2)))
    assert sorted(results) == [201, 409]
    with SessionLocal() as db:
        versions = db.scalars(
            select(AnnotationVersion).where(AnnotationVersion.annotation_id == task["id"])
        ).all()
        assert len(versions) == 1 and versions[0].number == 1
