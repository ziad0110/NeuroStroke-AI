from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

from app.db import SessionLocal
from app.imaging import gzip_image, synthetic_fixture
from app.models import Asset, now


def test_upload_expiry_and_concurrent_identical_sequence_rejection(signed):
    project = signed.get("/api/v1/me").json()["projects"][0]["id"]
    study = signed.post(
        "/api/v1/studies",
        json={
            "project_id": project,
            "study_code": "UPLOAD-" + uuid4().hex[:8],
            "subject_code": "UPLOAD-RECOVERY",
            "deidentified_confirmed": True,
        },
    ).json()
    uploads = [
        signed.post(
            "/api/v1/uploads/init",
            json={"study_id": study["id"], "sequence": seq, "filename": "input.nii.gz"},
        ).json()["upload_id"]
        for seq in ("DWI", "ADC", "FLAIR")
    ]
    with SessionLocal() as db:
        db.get(Asset, uploads[2]).created_at = now() - timedelta(hours=2)
        db.commit()
    assert signed.get(f"/api/v1/uploads/{uploads[2]}").json()["status"] == "expired"
    content = gzip_image(synthetic_fixture()["DWI"])
    assert (
        signed.post(
            "/api/v1/uploads/complete",
            params={"upload_id": uploads[2]},
            files={"file": ("input.nii.gz", content)},
        ).status_code
        == 409
    )

    def complete(ident):
        return signed.post(
            "/api/v1/uploads/complete", params={"upload_id": ident}, files={"file": ("input.nii.gz", content)}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(complete, uploads[:2]))
    assert sorted(results) == [200, 422]
    assert len(signed.get(f"/api/v1/studies/{study['id']}").json()["sequences"]) == 1
    assert sorted(signed.get(f"/api/v1/uploads/{ident}").json()["status"] for ident in uploads[:2]) == [
        "pending",
        "validated",
    ]
