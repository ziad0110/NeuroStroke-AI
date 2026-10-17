import base64
from datetime import timedelta
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread
from uuid import uuid4

import nibabel as nib
import numpy as np
import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.adapters import InferenceInput, RealModelAdapter
from app.config import settings
from app.contracts import AdapterError, ModelProfile, validate_output
from app.db import SessionLocal
from app.imaging import gzip_image, synthetic_fixture, validate_nifti
from app.job_engine import claim_job, process_job, recover_and_publish
from app.models import Job, Membership, Prediction, Study, now


def profile():
    return ModelProfile(
        required_sequences=["DWI"],
        preprocessing_owner="none",
        preprocessing_recipe="identity-v1",
        postprocessing_recipe="identity-v1",
    )


def demo_study(client):
    return next(
        s
        for s in client.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )


def wait_job(client, ident):
    import time

    for _ in range(200):
        job = client.get(f"/api/v1/inference-jobs/{ident}").json()
        if job["status"] in {"completed", "failed"}:
            return job
        time.sleep(0.02)
    raise AssertionError("Job did not reach a terminal state")


def test_contract_and_spatial_output_validation():
    with pytest.raises(ValidationError, match="duplicates"):
        ModelProfile(required_sequences=["DWI", "DWI"], preprocessing_recipe="x", postprocessing_recipe="x")
    image = synthetic_fixture()["MASK"]
    _, grid = validate_nifti(gzip_image(image))
    result, _ = validate_output(gzip_image(image), grid)
    assert set(np.unique(result.get_fdata())) == {0, 1}
    incorrect = nib.Nifti1Image(np.zeros(image.shape, dtype=np.float32), image.affine.copy())
    incorrect.affine[0, 3] += 1
    incorrect.header.set_xyzt_units("mm")
    with pytest.raises(AdapterError, match="original source voxel grid"):
        validate_output(gzip_image(incorrect), grid)
    incorrect = nib.Nifti1Image(np.full(image.shape, 0.2, dtype=np.float32), image.affine)
    incorrect.header.set_xyzt_units("mm")
    with pytest.raises(AdapterError, match="binary"):
        validate_output(gzip_image(incorrect), grid)
    incorrect = nib.Nifti1Image(np.full(image.shape, 1.2, dtype=np.float32), image.affine)
    incorrect.header.set_xyzt_units("mm")
    with pytest.raises(AdapterError, match="Probabilities"):
        validate_output(gzip_image(incorrect), grid, probability=True)


def test_fixture_pipeline_version_selection_and_idempotency(signed):
    study = demo_study(signed)
    baseline = signed.get(f"/api/v1/studies/{study['id']}/viewer-manifest").json()
    fixture = next(m for m in signed.get("/api/v1/models").json() if m["adapter"] == "fixture")
    ready = signed.get(
        f"/api/v1/studies/{study['id']}/readiness", params={"model_version_id": fixture["id"]}
    ).json()
    assert ready["model_ready"] and not ready["acquisition_quality_verified"]
    request = {"study_id": study["id"], "model_version_id": fixture["id"]}
    key = uuid4().hex
    first = signed.post("/api/v1/inference-jobs", json=request, headers={"Idempotency-Key": key})
    assert first.status_code == 202
    second = signed.post("/api/v1/inference-jobs", json=request, headers={"Idempotency-Key": key})
    assert second.json()["job_id"] == first.json()["job_id"]
    job = wait_job(signed, first.json()["job_id"])
    assert job["status"] == "completed", job
    prediction = signed.get(f"/api/v1/predictions/{job['prediction_id']}").json()
    assert prediction["source"] == "synthetic_fixture" and prediction["mask_asset_id"]
    selected = signed.get(
        f"/api/v1/studies/{study['id']}/viewer-manifest", params={"prediction_id": prediction["id"]}
    ).json()
    assert selected["mask"]["id"] == prediction["mask_asset_id"]
    assert selected["measurement"]["volume_ml"] == baseline["measurement"]["volume_ml"]
    assert selected["prediction"]["provenance"]["is_demo"]
    assert not selected["trustmap"]["available"]
    # Redelivery cannot publish a second prediction for a completed job.
    process_job(job["job_id"])
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Prediction)
                .where(Prediction.inference_job_id == job["job_id"])
            )
            == 1
        )
    # A version from a different study in the same project must never be overlaid.
    other = signed.post(
        "/api/v1/studies",
        json={
            "project_id": study["project_id"],
            "study_code": "CROSS-" + uuid4().hex[:8],
            "subject_code": "SUB-OTHER",
            "deidentified_confirmed": True,
        },
    ).json()
    assert (
        signed.get(
            f"/api/v1/studies/{other['id']}/viewer-manifest", params={"prediction_id": prediction["id"]}
        ).status_code
        == 422
    )
    rejected = signed.post(
        "/api/v1/inference-jobs", json={**request, "study_id": other["id"]}, headers={"Idempotency-Key": key}
    )
    assert rejected.status_code == 409
    # Fixture is never enabled on arbitrary uploaded studies.
    assert not signed.get(
        f"/api/v1/studies/{other['id']}/readiness", params={"model_version_id": fixture["id"]}
    ).json()["model_ready"]


def test_atomic_claim_and_recovery_fence(signed, monkeypatch):
    study = demo_study(signed)
    model = next(m for m in signed.get("/api/v1/models").json() if m["adapter"] == "mock")
    user_id = signed.get("/api/v1/me").json()["id"]
    with SessionLocal() as db:
        isolated = Study(
            project_id=study["project_id"], study_code="LEASE-" + uuid4().hex, subject_code="SUB-LEASE"
        )
        db.add(isolated)
        db.flush()
        job = Job(
            project_id=study["project_id"],
            study_id=isolated.id,
            model_version_id=model["id"],
            requested_by=user_id,
        )
        db.add(job)
        db.commit()
        ident = job.id
        assert claim_job(db, ident, "first-attempt")
        assert not claim_job(db, ident, "second-attempt")
        job = db.get(Job, ident, populate_existing=True)
        job.lease_expires_at = now() - timedelta(seconds=1)
        db.commit()
    delivered = []
    monkeypatch.setattr("app.job_engine.dispatch", lambda value: delivered.append(value))
    recover_and_publish()
    assert ident in delivered
    with SessionLocal() as db:
        job = db.get(Job, ident)
        assert job.status == "queued" and job.claim_token is None
        assert claim_job(db, ident, "replacement")
        from app.job_engine import transition

        with pytest.raises(AdapterError, match="no longer owns"):
            transition(db, ident, "first-attempt", "completed", "must not publish")
        db.rollback()
        job = db.get(Job, ident)
        job.status = "failed"
        db.commit()


def test_registry_permissions_checksums_and_immutable_versions(signed, monkeypatch):
    me = signed.get("/api/v1/me").json()
    artifact = b"Opaque test artifact. Not executable model weights."
    payload = {
        "project_id": me["projects"][0]["id"],
        "name": "Contract test model",
        "version": "v-" + uuid4().hex[:8],
        "profile": profile().model_dump(),
        "weights_sha256": hashlib.sha256(artifact).hexdigest(),
        "source_revision": "test-commit-123",
        "environment": {"runtime": "test"},
    }
    assert signed.post("/api/v1/models", json=payload).status_code == 403
    with SessionLocal() as db:
        member = db.get(Membership, (payload["project_id"], me["id"]))
        member.role = "ml_engineer"
        db.commit()
    try:
        response = signed.post("/api/v1/models", json=payload)
        assert response.status_code == 201, response.text
        model = response.json()
        assert model["status"] == "draft"
        assert (
            signed.post(
                f"/api/v1/models/{model['id']}/weights", files={"file": ("weights.bin", b"wrong")}
            ).status_code
            == 422
        )
        assert (
            signed.post(
                f"/api/v1/models/{model['id']}/weights", files={"file": ("weights.bin", artifact)}
            ).status_code
            == 200
        )
        assert (
            signed.post(
                f"/api/v1/models/{model['id']}/weights", files={"file": ("weights.bin", artifact)}
            ).status_code
            == 409
        )
        monkeypatch.setattr(settings(), "model_service_url", "http://127.0.0.1:1")
        activated = signed.post(f"/api/v1/models/{model['id']}/status", json={"status": "ready"})
        assert activated.status_code == 200
        assert signed.post("/api/v1/models", json=payload).status_code == 409
    finally:
        with SessionLocal() as db:
            member = db.get(Membership, (payload["project_id"], me["id"]))
            member.role = "researcher"
            db.commit()


def test_real_adapter_wire_protocol_and_provenance_rejection(monkeypatch):
    image = synthetic_fixture()["MASK"]
    content = gzip_image(image)
    _, grid = validate_nifti(content)
    swap_id = [False]

    class Service(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert self.path == "/v1/predict"
            assert base64.b64decode(request["sequences"]["DWI"]["nii_gz_base64"]) == content
            response = {
                key: request[key]
                for key in (
                    "contract_version",
                    "study_id",
                    "job_id",
                    "model_version_id",
                    "weights_sha256",
                    "input_sha256",
                )
            }
            response.update(
                mask_nii_gz_base64=base64.b64encode(content).decode(),
                transforms=[],
                preprocessing_version="identity-test-v1",
                postprocessing_version="identity-test-v1",
            )
            if swap_id[0]:
                response["study_id"] = "different-study"
            data = json.dumps(response).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setattr(settings(), "model_service_url", f"http://127.0.0.1:{server.server_port}")
    request = InferenceInput(
        sequences={"DWI": content},
        geometry={"DWI": grid},
        model_version="test-v1",
        is_synthetic=True,
        study_id="test-study",
        job_id="test-job",
        profile=profile().model_dump(),
        input_sha256={"DWI": hashlib.sha256(content).hexdigest()},
        weights_sha256="a" * 64,
    )
    try:
        response = RealModelAdapter().predict(request)
        assert response["mask"] == content and not response["provenance"]["is_demo"]
        swap_id[0] = True
        with pytest.raises(AdapterError, match="does not belong"):
            RealModelAdapter().predict(request)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
