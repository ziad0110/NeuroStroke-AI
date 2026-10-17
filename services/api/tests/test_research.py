import time
from uuid import uuid4
from urllib.parse import urlparse, parse_qs
import nibabel as nib
import numpy as np
import pytest
from sqlalchemy.exc import IntegrityError
from app.db import SessionLocal
from app.models import User, Project, Study, Asset, Membership
from app.security import token
from app.imaging import measure_mask, synthetic_fixture, gzip_image, validate_nifti


def test_auth_and_cookie(client):
    assert client.get("/api/v1/studies").status_code == 401
    r = client.post("/api/v1/auth/demo")
    assert r.status_code == 200
    assert "HttpOnly" in r.headers["set-cookie"]
    assert client.get("/api/v1/me").json()["projects"][0]["role"] == "researcher"
    assert client.post("/api/v1/auth/login", json={"email": "x", "password": "y"}).status_code == 401
    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/studies").status_code == 401


def test_manifest_measurement_and_access(signed):
    study = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )
    m = signed.get(f"/api/v1/studies/{study['id']}/viewer-manifest").json()
    assert m["aligned"] and m["mask"] and not m["trustmap"]["available"]
    assert len(m["volumes"]) == 3 and m["measurement"]["volume_ml"] > 0
    assert signed.get(m["volumes"][0]["url"]).status_code == 200
    invalid = m["volumes"][0]["url"].replace("access=", "access=invalid")
    assert signed.get(invalid).status_code == 401
    assert m["measurement"]["source"] == "synthetic_reference"


def test_create_upload_validate_and_no_overwrite(signed):
    project = signed.get("/api/v1/me").json()["projects"][0]["id"]
    payload = {
        "project_id": project,
        "study_code": "TEST-" + uuid4().hex[:8],
        "subject_code": "TEST-SUB",
        "deidentified_confirmed": True,
    }
    study = signed.post("/api/v1/studies", json=payload)
    assert study.status_code == 201
    ident = study.json()["id"]
    assert signed.post("/api/v1/studies", json=payload).status_code == 409
    bad = signed.post(
        "/api/v1/uploads/init", json={"study_id": ident, "filename": "../x.nii", "sequence": "DWI"}
    )
    assert bad.status_code == 422
    upload = signed.post(
        "/api/v1/uploads/init", json={"study_id": ident, "filename": "test.nii.gz", "sequence": "DWI"}
    ).json()
    url = f"/api/v1/uploads/complete?upload_id={upload['upload_id']}"
    assert signed.post(url, files={"file": ("bad.nii", b"fake")}).status_code == 422
    image = synthetic_fixture()["DWI"]
    image.header["descrip"] = b"should not persist"
    response = signed.post(url, files={"file": ("valid.nii.gz", gzip_image(image))})
    assert response.status_code == 200
    assert signed.post(url, files={"file": ("valid.nii.gz", gzip_image(image))}).status_code == 409
    manifest = signed.get(f"/api/v1/studies/{ident}/viewer-manifest").json()
    content = signed.get(manifest["volumes"][0]["url"]).content
    import gzip

    cleaned = nib.Nifti1Image.from_bytes(gzip.decompress(content))
    assert cleaned.header["descrip"].item() == b""
    assert manifest["mask"] is None and manifest["measurement"] is None


def test_dryrun_never_invents_results(signed):
    study = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )
    model = signed.get("/api/v1/models").json()[0]
    response = signed.post(
        "/api/v1/inference-jobs", json={"study_id": study["id"], "model_version_id": model["id"]}
    )
    assert response.status_code == 202
    for _ in range(100):
        job = signed.get("/api/v1/inference-jobs/" + response.json()["job_id"]).json()
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(0.03)
    assert job["status"] == "completed"
    pred = signed.get("/api/v1/predictions/" + job["prediction_id"]).json()
    assert pred["mask_asset_id"] is None and pred["lesion_volume_ml"] is None
    assert pred["provenance"]["is_demo"]
    timeline = signed.get(f"/api/v1/studies/{study['id']}/timeline").json()
    assert any(e["kind"] == "job.completed" for e in timeline)


def test_project_isolation_and_db_constraints(signed):
    origin = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )
    manifest = signed.get(f"/api/v1/studies/{origin['id']}/viewer-manifest").json()
    with SessionLocal() as db:
        user = User(email=uuid4().hex + "@test.invalid", display_name="Other researcher")
        project = Project(code=uuid4().hex, name="Other project")
        db.add_all([user, project])
        db.flush()
        db.add(Membership(project_id=project.id, user_id=user.id, role="viewer"))
        other = Study(project_id=project.id, study_code="OTHER", subject_code="OTHER")
        db.add(other)
        db.commit()
        other_id, project_id, user_id = other.id, project.id, user.id
        bad = Asset(project_id=project.id, study_id=origin["id"], storage_key=uuid4().hex, sequence="DWI")
        db.add(bad)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    signed.cookies.clear()
    signed.headers["Authorization"] = "Bearer " + token(user_id)
    for endpoint in [
        f"/studies/{origin['id']}",
        f"/studies/{origin['id']}/viewer-manifest",
        f"/studies/{origin['id']}/timeline",
    ]:
        assert signed.get("/api/v1" + endpoint).status_code == 404
    assert (
        signed.post(
            "/api/v1/uploads/init", json={"study_id": origin["id"], "sequence": "DWI", "filename": "x.nii"}
        ).status_code
        == 404
    )
    assert (
        signed.post(
            "/api/v1/studies",
            json={
                "project_id": project_id,
                "study_code": "FORBIDDEN",
                "subject_code": "SUB",
                "deidentified_confirmed": True,
            },
        ).status_code
        == 403
    )
    # Membership is rechecked at download time even for an unexpired signed URL.
    parsed = urlparse(manifest["volumes"][0]["url"])
    claims = parse_qs(parsed.query)
    from app.security import decode

    owner_id = decode(claims["access"][0], "asset")["sub"]
    with SessionLocal() as db:
        owner = db.get(Membership, (origin["project_id"], owner_id))
        old_role = owner.role
        db.delete(owner)
        db.commit()
    try:
        assert signed.get(manifest["volumes"][0]["url"]).status_code == 404
    finally:
        with SessionLocal() as db:
            db.add(Membership(project_id=origin["project_id"], user_id=owner_id, role=old_role))
            db.commit()
    assert signed.get("/api/v1/studies/" + other_id).status_code == 200


def test_geometry_and_empty_masks():
    mask = np.zeros((5, 6, 7))
    mask[1:3, 2:4, 3:5] = 1
    affine = np.array([[2, 0.5, 0, 10], [0, 3, 0, -20], [0, 0, 5, 30], [0, 0, 0, 1.0]])
    m = measure_mask(mask, affine)
    assert m["volume_ml"] == 0.24 and m["components"] == 1
    assert m["centroid_world_mm"] == [14.25, -12.5, 47.5]
    assert m["bbox_voxel_inclusive"] == [[1, 2, 3], [2, 3, 4]]
    empty = measure_mask(np.zeros((3, 3, 3)), np.eye(4))
    assert empty["volume_ml"] == 0 and empty["centroid_world_mm"] is None


def test_reject_ambiguous_geometry_and_4d():
    image = nib.Nifti1Image(np.zeros((3, 3, 3, 2)), np.eye(4))
    image.header.set_xyzt_units("mm")
    with pytest.raises(ValueError, match="3D"):
        validate_nifti(image.to_bytes())
    image = nib.Nifti1Image(np.zeros((3, 3, 3)), np.eye(4))
    with pytest.raises(ValueError, match="units"):
        validate_nifti(image.to_bytes())


def test_origin_guard(signed):
    assert (
        signed.post("/api/v1/auth/logout", headers={"Origin": "https://untrusted.invalid"}).status_code == 403
    )


def test_request_limit_and_password_login(client):
    assert (
        client.post(
            "/api/v1/auth/login", content=b"{}", headers={"Content-Length": str(40 * 1024**2)}
        ).status_code
        == 413
    )
    from app.security import passwords

    with SessionLocal() as db:
        user = User(
            email=uuid4().hex + "@test.invalid",
            display_name="Password account",
            password_hash=passwords.hash("test-research-password"),
        )
        db.add(user)
        db.commit()
        email = user.email
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "test-research-password"})
    assert response.status_code == 200
    assert client.get("/api/v1/me").json()["display_name"] == "Password account"
