import hashlib

from sqlalchemy import select

from .db import SessionLocal
from .imaging import PIPELINE, gzip_image, measure_mask, synthetic_fixture, validate_nifti
from .models import Asset, Measurement, Membership, ModelVersion, Project, Series, Study, TimelineEvent, User
from .storage import storage
from .research_core import subject_for, model_definition_for


def seed_demo():
    with SessionLocal() as db:
        project = db.scalar(select(Project).where(Project.code == "SYNTHETIC-LAB"))
        if project:
            for study in db.scalars(
                select(Study).where(Study.project_id == project.id, Study.subject_id.is_(None))
            ).all():
                study.subject_id = subject_for(db, project.id, study.subject_code).id
            for model in db.scalars(
                select(ModelVersion).where(
                    ModelVersion.project_id == project.id, ModelVersion.model_id.is_(None)
                )
            ).all():
                model.model_id = model_definition_for(db, project.id, model.name).id
            db.commit()
            seed_fixture_model(db, project)
            seed_followup_study(db, project)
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
            subject_id=subject_for(db, project.id, "PHANTOM-001").id,
            is_demo=True,
            qc_status="passed",
        )
        db.add(study)
        db.add(
            ModelVersion(
                project_id=project.id,
                name="Pipeline Demo Adapter",
                model_id=model_definition_for(db, project.id, "Pipeline Demo Adapter").id,
                version="mock-v1",
                adapter="mock",
                required_sequences=["DWI"],
                status="ready",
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
        seed_fixture_model(db, project)
        seed_followup_study(db, project)


def seed_fixture_model(db, project):
    if db.scalar(
        select(ModelVersion.id).where(
            ModelVersion.project_id == project.id, ModelVersion.adapter == "fixture"
        )
    ):
        return
    db.add(
        ModelVersion(
            project_id=project.id,
            name="Synthetic integration fixture",
            model_id=model_definition_for(db, project.id, "Synthetic integration fixture").id,
            version="fixture-v1",
            adapter="fixture",
            required_sequences=["DWI"],
            status="ready",
            profile={"contract_version": "1.0", "fixture_only": True},
        )
    )
    db.commit()


def seed_followup_study(db, project):
    if db.scalar(
        select(Study.id).where(Study.project_id == project.id, Study.study_code == "SYN-002")
    ):
        return
    import nibabel as nib
    from scipy.ndimage import binary_dilation

    followup = Study(
        project_id=project.id,
        study_code="SYN-002",
        subject_code="PHANTOM-001",
        subject_id=subject_for(db, project.id, "PHANTOM-001").id,
        is_demo=True,
        qc_status="passed",
    )
    db.add(followup)
    db.flush()

    fixture_items = synthetic_fixture()
    for seq, img in fixture_items.items():
        arr = img.get_fdata().copy()
        if seq == "MASK":
            evolved = binary_dilation(arr > 0, iterations=1).astype(arr.dtype)
            img = nib.Nifti1Image(evolved, img.affine)
            img.set_sform(img.affine, 1)
            img.set_qform(img.affine, 1, strip_shears=True)
            img.header.set_xyzt_units("mm")
        content = gzip_image(img)
        _, geometry = validate_nifti(content)
        asset = Asset(
            project_id=project.id,
            study_id=followup.id,
            storage_key=f"{project.id}/{followup.id}/{seq}.nii.gz",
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
            db.add(
                Series(
                    project_id=project.id,
                    study_id=followup.id,
                    asset_id=asset.id,
                    sequence_type=seq,
                )
            )
    db.add(
        TimelineEvent(
            project_id=project.id,
            study_id=followup.id,
            kind="fixture.generated",
            detail={
                "generator": "analytic-phantom-followup-v1",
                "seed": "deterministic",
                "timepoint": "followup_48h",
                "paired_study": "SYN-001",
            },
        )
    )
    db.commit()

