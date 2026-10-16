import hashlib

from sqlalchemy import select

from .db import SessionLocal
from .imaging import PIPELINE, gzip_image, measure_mask, synthetic_fixture, validate_nifti
from .models import Asset, Measurement, Membership, ModelVersion, Project, Series, Study, TimelineEvent, User
from .storage import storage


def seed_demo():
    with SessionLocal() as db:
        project = db.scalar(select(Project).where(Project.code == "SYNTHETIC-LAB"))
        if project:
            return
        user = User(email="demo@neurostroke.invalid", display_name="Demo Researcher")
        project = Project(code="SYNTHETIC-LAB", name="Synthetic Research Lab", is_demo=True)
        db.add_all([user, project])
        db.flush()
        db.add(Membership(project_id=project.id, user_id=user.id, role="researcher"))
        study = Study(
            project_id=project.id,
            study_code="SYN-001",
            subject_code="PHANTOM-001",
            is_demo=True,
            qc_status="passed",
        )
        db.add(study)
        db.add(
            ModelVersion(
                project_id=project.id,
                name="Pipeline Demo Adapter",
                version="mock-v1",
                adapter="mock",
                required_sequences=["DWI"],
            )
        )
        db.flush()
        for seq, img in synthetic_fixture().items():
            content = gzip_image(img)
            _, geometry = validate_nifti(content)
            asset = Asset(
                project_id=project.id,
                study_id=study.id,
                storage_key=f"{project.id}/{study.id}/{seq}.nii.gz",
                purpose="mask" if seq == "MASK" else "raw_image",
                sequence=seq,
                size_bytes=len(content),
                sha256=hashlib.sha256(content).hexdigest(),
                status="validated",
                geometry=geometry,
            )
            storage.put(asset.storage_key, content)
            db.add(asset)
            db.flush()
            if seq == "MASK":
                db.add(
                    Measurement(
                        project_id=project.id,
                        mask_asset_id=asset.id,
                        pipeline_version=PIPELINE,
                        source="synthetic_reference",
                        values=measure_mask(img.get_fdata(), img.affine),
                    )
                )
            else:
                db.add(Series(project_id=project.id, study_id=study.id, asset_id=asset.id, sequence_type=seq))
        db.add(
            TimelineEvent(
                project_id=project.id,
                study_id=study.id,
                kind="fixture.generated",
                detail={
                    "generator": "analytic-phantom-v1",
                    "seed": "deterministic",
                    "source": "Synthetic; no patient, no AI model",
                },
            )
        )
        db.commit()
