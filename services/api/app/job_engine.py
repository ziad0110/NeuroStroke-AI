"""Durable queue intent, atomic claims, fenced publication and lease recovery."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import hashlib
import logging
import time
from uuid import uuid4

from celery import Celery
from sqlalchemy import or_, select, update

from .adapters import InferenceInput, adapter_for
from .config import settings
from .contracts import AdapterError, validate_output
from .db import SessionLocal
from .models import Job, ModelVersion, Prediction, Study, TimelineEvent, WorkerHeartbeat, now
from .research_core import generated_phantom, input_assets, readiness, store_image
from .storage import storage

logger = logging.getLogger("neurostroke.jobs")
ACTIVE = ("validating", "preprocessing", "running", "postprocessing")
celery_app = Celery("neurostroke", broker=settings().redis_url)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_time_limit=settings().model_timeout_seconds + 60,
    task_soft_time_limit=settings().model_timeout_seconds + 45,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    beat_schedule={"recover-and-publish": {"task": "neurostroke.tick", "schedule": 10.0}},
)
pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="research-job")


def heartbeat(db, name):
    item = db.get(WorkerHeartbeat, name)
    if item:
        item.updated_at = now()
    else:
        db.add(WorkerHeartbeat(name=name, updated_at=now()))
    db.commit()


def claim_job(db, job_id, stamp):
    result = db.execute(
        update(Job)
        .execution_options(synchronize_session="fetch")
        .where(Job.id == job_id, Job.status == "queued")
        .values(
            status="validating",
            claim_token=stamp,
            attempts=Job.attempts + 1,
            started_at=now(),
            lease_expires_at=now()
            + timedelta(seconds=max(settings().job_lease_seconds, settings().model_timeout_seconds + 60)),
        )
    )
    db.commit()
    return result.rowcount == 1


def transition(db, job_id, stamp, status, message):
    result = db.execute(
        update(Job)
        .execution_options(synchronize_session="fetch")
        .where(Job.id == job_id, Job.claim_token == stamp, Job.status.in_(ACTIVE))
        .values(status=status, status_message=message)
    )
    if not result.rowcount:
        raise AdapterError("CLAIM_LOST", "This attempt no longer owns the job")
    job = db.get(Job, job_id, populate_existing=True)
    db.add(
        TimelineEvent(
            project_id=job.project_id,
            study_id=job.study_id,
            kind=f"job.{status}",
            detail={"job_id": job.id, "attempt": job.attempts, "message": message},
        )
    )
    db.commit()
    return job


@celery_app.task(name="neurostroke.process", acks_late=True)
def process_job(job_id):
    stamp, written, start = str(uuid4()), [], time.monotonic()
    with SessionLocal() as db:
        if not claim_job(db, job_id, stamp):
            return
        try:
            job = db.get(Job, job_id)
            study, model = db.get(Study, job.study_id), db.get(ModelVersion, job.model_version_id)
            ready = readiness(db, study, model)
            if not ready["model_ready"]:
                raise AdapterError("INPUT_NOT_READY", "; ".join(ready["reasons"]))
            assets = input_assets(db, study)
            selected = {name: assets[name] for name in model.required_sequences}
            data = {name: storage.get(asset.storage_key) for name, asset in selected.items()}
            if any(
                hashlib.sha256(data[name]).hexdigest() != asset.sha256 for name, asset in selected.items()
            ):
                raise AdapterError("INPUT_CHECKSUM_MISMATCH", "Stored input checksum does not match")
            reference = next(iter(selected.values())).geometry
            request = InferenceInput(
                sequences=data,
                geometry={name: a.geometry for name, a in selected.items()},
                model_version=model.id,
                is_synthetic=generated_phantom(db, study),
                study_id=study.id,
                job_id=job.id,
                profile=model.profile,
                input_sha256={name: a.sha256 for name, a in selected.items()},
                weights_sha256=model.weights_sha256,
            )
            if model.adapter == "http":
                transition(
                    db, job.id, stamp, "preprocessing", "Model service owns the declared preprocessing recipe"
                )
            transition(db, job.id, stamp, "running", "Executing " + model.adapter + " adapter")
            result = adapter_for(model.adapter).predict(request)
            transition(
                db, job.id, stamp, "postprocessing", "Validating returned artifacts and source voxel grid"
            )
            source = {"mock": "mock", "fixture": "synthetic_fixture", "http": "model_output"}[model.adapter]
            output_assets = {}
            for kind, purpose in (("mask", "prediction_mask"), ("probability", "probability")):
                content = result.get(kind)
                if content is not None:
                    image, geometry = validate_output(content, reference, probability=kind == "probability")
                    key = f"{job.project_id}/{study.id}/predictions/{job.id}/{stamp}/{kind}.nii.gz"
                    written.append(key)
                    output_assets[kind] = store_image(db, study, image, geometry, key, purpose, source)
            if model.adapter != "mock" and "mask" not in output_assets:
                raise AdapterError("MISSING_MASK", "Non-mock adapters must return a validated mask")
            provenance = {
                **result["provenance"],
                "contract_version": "1.0",
                "model_version_id": model.id,
                "model_name": model.name,
                "model_version": model.version,
                "weights_sha256": model.weights_sha256,
                "source_revision": model.source_revision,
                "profile": model.profile,
                "input_sha256": request.input_sha256,
                "elapsed_seconds": round(time.monotonic() - start, 4),
            }
            # Fencing check and publication are in the SAME transaction as result insertion.
            done = db.execute(
                update(Job)
                .execution_options(synchronize_session="fetch")
                .where(Job.id == job.id, Job.claim_token == stamp, Job.status == "postprocessing")
                .values(
                    status="completed",
                    completed_at=now(),
                    lease_expires_at=None,
                    error_code=None,
                    status_message="Dry run complete. No AI result was produced."
                    if model.adapter == "mock"
                    else "Validated output stored; research use only",
                )
            )
            if not done.rowcount:
                raise AdapterError("CLAIM_LOST", "Result discarded because the attempt lost its claim")
            db.add(
                Prediction(
                    project_id=job.project_id,
                    study_id=study.id,
                    inference_job_id=job.id,
                    mask_asset_id=output_assets["mask"].id if "mask" in output_assets else None,
                    probability_asset_id=output_assets["probability"].id
                    if "probability" in output_assets
                    else None,
                    source=source,
                    provenance=provenance,
                )
            )
            db.add(
                TimelineEvent(
                    project_id=job.project_id,
                    study_id=study.id,
                    kind="job.completed",
                    detail={"job_id": job.id, "source": source},
                )
            )
            db.commit()
            written.clear()
        except Exception as exc:
            db.rollback()
            code = exc.code if isinstance(exc, AdapterError) else "PIPELINE_FAILED"
            message = (
                exc.message
                if isinstance(exc, AdapterError)
                else "Processing failed; inspect the recorded inputs and retry"
            )
            failed = db.execute(
                update(Job)
                .execution_options(synchronize_session="fetch")
                .where(Job.id == job_id, Job.claim_token == stamp, Job.status.in_(ACTIVE))
                .values(
                    status="failed",
                    error_code=code,
                    status_message=message[:256],
                    completed_at=now(),
                    lease_expires_at=None,
                )
            )
            if failed.rowcount:
                job = db.get(Job, job_id, populate_existing=True)
                db.add(
                    TimelineEvent(
                        project_id=job.project_id,
                        study_id=job.study_id,
                        kind="job.failed",
                        detail={"job_id": job.id, "code": code},
                    )
                )
            db.commit()
            logger.warning("job_failed job_id=%s code=%s", job_id, code)
        finally:
            for key in written:
                try:
                    storage.delete(key)
                except Exception:
                    logger.warning("orphan_cleanup_failed job_id=%s", job_id)


def dispatch(job_id):
    # Queue intent is persisted in Job. Duplicate deliveries are harmless due to claim_job.
    if settings().job_backend == "celery":
        process_job.delay(job_id)
    else:
        pool.submit(process_job, job_id)


@celery_app.task(name="neurostroke.experiment_run", acks_late=True)
def process_experiment_run(run_id):
    """Execute a queued batch experiment run asynchronously across all snapshot split cases."""
    from .routes_science import execute_experiment_run_by_id

    execute_experiment_run_by_id(run_id)


def dispatch_experiment_run(run_id):
    if settings().job_backend == "celery":
        process_experiment_run.delay(run_id)
    else:
        pool.submit(process_experiment_run, run_id)


def recover_and_publish():
    from .uploads import expire_uploads

    with SessionLocal() as cleanup:
        expire_uploads(cleanup)
    with SessionLocal() as db:
        expired = db.scalars(select(Job).where(Job.status.in_(ACTIVE), Job.lease_expires_at < now())).all()
        for job in expired:
            stamp = job.claim_token
            terminal = job.attempts >= settings().max_job_attempts
            changed = db.execute(
                update(Job)
                .execution_options(synchronize_session="fetch")
                .where(
                    Job.id == job.id,
                    Job.claim_token == stamp,
                    Job.status.in_(ACTIVE),
                    Job.lease_expires_at < now(),
                )
                .values(
                    status="failed" if terminal else "queued",
                    claim_token=None,
                    lease_expires_at=None,
                    next_dispatch_at=now(),
                    completed_at=now() if terminal else None,
                    error_code="ATTEMPTS_EXHAUSTED" if terminal else None,
                    status_message="Expired attempt recovered; input validation will be repeated",
                )
            )
            if changed.rowcount:
                db.add(
                    TimelineEvent(
                        project_id=job.project_id,
                        study_id=job.study_id,
                        kind="job.recovered",
                        detail={"job_id": job.id, "terminal": terminal},
                    )
                )
        db.commit()
        pending = db.scalars(
            select(Job.id)
            .where(Job.status == "queued", or_(Job.next_dispatch_at.is_(None), Job.next_dispatch_at <= now()))
            .limit(50)
        ).all()
        for ident in pending:
            reserved = db.execute(
                update(Job)
                .execution_options(synchronize_session="fetch")
                .where(
                    Job.id == ident,
                    Job.status == "queued",
                    or_(Job.next_dispatch_at.is_(None), Job.next_dispatch_at <= now()),
                )
                .values(next_dispatch_at=now() + timedelta(seconds=30))
            )
            db.commit()
            if reserved.rowcount:
                try:
                    dispatch(ident)
                except Exception:
                    logger.warning("queue_publish_pending job_id=%s", ident)


@celery_app.task(name="neurostroke.tick")
def tick():
    recover_and_publish()
    with SessionLocal() as db:
        heartbeat(db, "celery")


def local_dispatch_loop(stop):
    while not stop.is_set():
        try:
            recover_and_publish()
            with SessionLocal() as db:
                heartbeat(db, "thread")
        except Exception:
            logger.warning("dispatcher_tick_failed")
        stop.wait(2)
