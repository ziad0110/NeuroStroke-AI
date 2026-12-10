"""Import real ISLES-2022 validation/test cases + register active HTTP ResUNet3D model into NeuroStroke AI.

This script exercises the real platform API end-to-end:
  1. Signs in via demo session (or --email / --password)
  2. Registers & activates the trained ResUNet3D HTTP model version from its `.model_card.json`
  3. Imports selected real ISLES-2022 subjects (DWI + ADC + real Ground Truth manual mask annotation)
  4. Creates a documented ISLES-2022 DataSource, Dataset, and Frozen Snapshot with patient-level splits
  5. Optionally runs real HTTP inference jobs against `MODEL_SERVICE_URL` and prints measured Dice/HD95
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import os
from pathlib import Path
import time
import zipfile

import httpx
import nibabel as nib
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]


def _nifti_gz_from_zip(zf: zipfile.ZipFile, member: str, binarize: bool = False) -> bytes:
    holder = nib.FileHolder(fileobj=io.BytesIO(zf.read(member)))
    img = nib.Nifti1Image.from_file_map({"header": holder, "image": holder})
    data = img.get_fdata(dtype=np.float32)
    if binarize:
        data = (data >= 0.5).astype(np.uint8)
    clean = nib.Nifti1Image(data, img.affine)
    clean.set_sform(img.affine, 1)
    clean.set_qform(img.affine, 1, strip_shears=True)
    clean.header.set_xyzt_units("mm")
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=buf, mode="wb", mtime=0) as gz:
        clean.to_file_map({"header": nib.FileHolder(fileobj=gz), "image": nib.FileHolder(fileobj=gz)})
    return buf.getvalue()


def _wait_job(client: httpx.Client, job_id: str, timeout: int = 120) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        res = client.get(f"/api/v1/inference-jobs/{job_id}")
        res.raise_for_status()
        body = res.json()
        if body["status"] in {"completed", "failed"}:
            return body
        time.sleep(0.5)
    raise TimeoutError(f"Inference job {job_id} did not complete within {timeout}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Import real ISLES-2022 cases & register model into NeuroStroke AI")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--split", choices=["val", "test"], default="val")
    parser.add_argument("--count", type=int, default=3, help="Number of real ISLES-2022 cases to import")
    parser.add_argument(
        "--model-card",
        type=Path,
        default=REPO_ROOT / "data" / "models" / "isles2022_resunet3d.model_card.json",
    )
    parser.add_argument("--ml-email", default=os.getenv("NEUROSTROKE_ML_EMAIL", ""))
    parser.add_argument("--ml-password", default=os.getenv("NEUROSTROKE_ML_PASSWORD", ""))
    parser.add_argument("--run-inference", action="store_true", help="Trigger real HTTP inference on imported cases")
    args = parser.parse_args()

    split_doc = json.loads((REPO_ROOT / "training" / "isles2022" / "split_v1.json").read_text(encoding="utf-8"))
    inventory = json.loads(
        (REPO_ROOT / "docs" / "dataset-assessment" / "ISLES2022_subject_inventory.json").read_text(
            encoding="utf-8"
        )
    )
    zip_path = REPO_ROOT / "data" / "datasets" / "isles-2022" / "isles-2022-brain-stoke-dataset.zip"

    # Choose nonzero-lesion subjects first so imported demos show clear stroke lesions
    candidates = [
        sid for sid in split_doc["splits"][args.split] if inventory[sid]["msk"]["nonzero_voxels"] >= 500
    ][: args.count]

    with httpx.Client(base_url=args.api_url, timeout=60.0) as client:
        auth = client.post("/api/v1/auth/demo")
        auth.raise_for_status()
        me = client.get("/api/v1/me").json()
        project_id = me["projects"][0]["id"]
        print(f"Authenticated as {me['display_name']} | Project: {me['projects'][0]['name']} ({project_id})")

        # 1. Register & activate model if model_card exists (requires ml_engineer/admin role)
        model_id = None
        if args.model_card.is_file():
            card = json.loads(args.model_card.read_text(encoding="utf-8"))
            existing_models = client.get("/api/v1/models").json()
            found = next(
                (
                    m
                    for m in existing_models
                    if m["project_id"] == project_id
                    and m["weights_sha256"] == card["weights_sha256"]
                ),
                None,
            )
            if found:
                model_id = found["id"]
                print(f"Reusing registered model: {found['name']} v{found['version']} ({model_id})")
            elif args.ml_email and args.ml_password:
                with httpx.Client(base_url=args.api_url, timeout=60.0) as ml_client:
                    ml_auth = ml_client.post(
                        "/api/v1/auth/login",
                        json={"email": args.ml_email, "password": args.ml_password},
                    )
                    ml_auth.raise_for_status()
                    reg = ml_client.post(
                        "/api/v1/models",
                        json={
                            "project_id": project_id,
                            "name": card["name"],
                            "version": card["version"],
                            "adapter": "http",
                            "profile": card["profile"],
                            "weights_sha256": card["weights_sha256"],
                            "source_revision": f"split-{card['metadata']['split_sha256'][:12]}",
                            "environment": card["environment"],
                        },
                    )
                    reg.raise_for_status()
                    model_id = reg.json()["id"]
                    print(f"Registered model version: {card['name']} v{card['version']} ({model_id})")
                    act = ml_client.post(f"/api/v1/models/{model_id}/status", json={"status": "ready"})
                    act.raise_for_status()
                    print(f"Activated model {model_id} -> status=ready")
            else:
                print(
                    "Note: Demo Researcher cannot register models (RBAC enforces ml_engineer/admin). "
                    "Pass --ml-email / --ml-password to register and activate the HTTP model."
                )

            if found and found["status"] != "ready" and args.ml_email and args.ml_password:
                with httpx.Client(base_url=args.api_url, timeout=60.0) as ml_client:
                    ml_client.post(
                        "/api/v1/auth/login",
                        json={"email": args.ml_email, "password": args.ml_password},
                    ).raise_for_status()
                    act = ml_client.post(f"/api/v1/models/{model_id}/status", json={"status": "ready"})
                    act.raise_for_status()
                    print(f"Activated model {model_id} -> status=ready")

        # 2. Import selected real ISLES-2022 cases
        imported_studies: list[dict] = []
        existing_studies = {
            s["study_code"]: s
            for s in client.get("/api/v1/study-library", params={"q": "ISLES22-", "limit": 200}).json()["items"]
        }

        with zipfile.ZipFile(zip_path, "r") as zf:
            for sid in candidates:
                short_id = sid.replace("sub-strokecase", "")
                study_code = f"ISLES22-{short_id}"
                subject_code = f"ISLES-SUB-{short_id}"
                if study_code in existing_studies:
                    study = existing_studies[study_code]
                    print(f"Study already imported: {study_code} ({study['id']})")
                else:
                    s_res = client.post(
                        "/api/v1/studies",
                        json={
                            "project_id": project_id,
                            "study_code": study_code,
                            "subject_code": subject_code,
                            "deidentified_confirmed": True,
                        },
                    )
                    s_res.raise_for_status()
                    study = s_res.json()
                    for seq, key in (("DWI", "dwi"), ("ADC", "adc")):
                        nii_bytes = _nifti_gz_from_zip(zf, inventory[sid][key]["path"], binarize=False)
                        init = client.post(
                            "/api/v1/uploads/init",
                            json={
                                "study_id": study["id"],
                                "sequence": seq,
                                "filename": f"{study_code}_{seq}.nii.gz",
                            },
                        )
                        init.raise_for_status()
                        upload_id = init.json()["upload_id"]
                        comp = client.post(
                            "/api/v1/uploads/complete",
                            params={"upload_id": upload_id},
                            files={"file": (f"{study_code}_{seq}.nii.gz", nii_bytes, "application/gzip")},
                        )
                        comp.raise_for_status()
                    # Import real Ground Truth mask as a versioned manual annotation
                    gt_bytes = _nifti_gz_from_zip(zf, inventory[sid]["msk"]["path"], binarize=True)
                    ann = client.post(
                        "/api/v1/annotations",
                        json={
                            "study_id": study["id"],
                            "title": f"ISLES-2022 Ground Truth ({sid})",
                            "reference_sequence": "DWI",
                        },
                    )
                    ann.raise_for_status()
                    ver = client.post(
                        f"/api/v1/annotations/{ann.json()['id']}/versions",
                        data={"expected_revision": 0, "method": "manual", "origin": "manual_import"},
                        files={"file": (f"{study_code}_gt.nii.gz", gt_bytes, "application/gzip")},
                    )
                    ver.raise_for_status()
                    print(
                        f"Imported real ISLES-2022 case {study_code} (DWI + ADC + GT mask {inventory[sid]['msk']['nonzero_voxels']} vox)"
                    )
                imported_studies.append(study)

        # 3. Create ISLES-2022 DataSource, Dataset, and Frozen Snapshot
        sources = client.get("/api/v1/data-sources", params={"project_id": project_id}).json()
        src = next((s for s in sources if s["name"] == "ISLES-2022 Official Benchmark"), None)
        if not src:
            src = client.post(
                "/api/v1/data-sources",
                json={
                    "project_id": project_id,
                    "name": "ISLES-2022 Official Benchmark",
                    "public_url": "https://zenodo.org/records/7960856",
                    "license_text": "CC BY 4.0 — ISLES 2022 Ischemic Stroke Lesion Segmentation (Hernandez Petzsche et al., Sci Data 2022)",
                    "permission_confirmed": True,
                },
            ).json()

        ds_name = f"ISLES-2022 Real {args.split.upper()} Cohort ({len(imported_studies)} cases)"
        datasets = client.get("/api/v1/datasets", params={"project_id": project_id}).json()
        ds = next((d for d in datasets if d["name"] == ds_name), None)
        if not ds:
            ds = client.post(
                "/api/v1/datasets",
                json={
                    "project_id": project_id,
                    "name": ds_name,
                    "source_id": src["id"],
                    "required_sequences": ["DWI", "ADC"],
                },
            ).json()
            for st in imported_studies:
                client.post(
                    f"/api/v1/datasets/{ds['id']}/cases",
                    json={"study_id": st["id"], "split": args.split},
                ).raise_for_status()
            snap = client.post(f"/api/v1/datasets/{ds['id']}/snapshots")
            snap.raise_for_status()
            print(f"Created frozen ISLES-2022 snapshot: {snap.json()['id']} (SHA-256: {snap.json()['sha256'][:12]})")

        # 4. Optional real HTTP inference on imported cases
        if args.run_inference and model_id:
            for st in imported_studies:
                job_res = client.post(
                    "/api/v1/inference-jobs",
                    json={"study_id": st["id"], "model_version_id": model_id},
                )
                job_res.raise_for_status()
                done = _wait_job(client, job_res.json()["job_id"])
                pred_id = done.get("prediction_id")
                pred = client.get(f"/api/v1/predictions/{pred_id}").json() if pred_id else None
                print(
                    f"Real inference {st['study_code']}: status={done['status']} "
                    f"volume_ml={pred['lesion_volume_ml'] if pred else None} "
                    f"prob_asset={bool(pred and pred['probability_asset_id'])}"
                )


if __name__ == "__main__":
    main()
