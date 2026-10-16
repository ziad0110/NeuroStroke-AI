from concurrent.futures import ThreadPoolExecutor

from celery import Celery
from sqlalchemy import select

from .adapters import InferenceInput, MockInferenceAdapter
from .config import settings
from .db import SessionLocal
from .models import Asset, Job, Prediction, Series, TimelineEvent, now

celery_app = Celery("neurostroke", broker=settings().redis_url)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_time_limit=120,
    task_soft_time_limit=100,
    worker_prefetch_multiplier=1,
)
pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="demo-job")


@celery_app.task(name="neurostroke.process", acks_late=True)
def process_job(job_id):
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if not job or job.status not in ("queued",):
            return
        try:

            def state(status, message):
                job.status, job.status_message = status, message
                db.add(
                    TimelineEvent(
                        project_id=job.project_id,
                        study_id=job.study_id,
                        kind=f"job.{status}",
                        detail={"job_id": job.id, "message": message},
                    )
                )
                db.commit()

            state("validating", "Checking registered, validated inputs")
            series = db.scalars(select(Series).where(Series.study_id == job.study_id)).all()
            if not series:
                raise ValueError("No validated MRI sequence is available")
            state("running", "Demo adapter only; preprocessing and AI inference are not performed")
            result = MockInferenceAdapter().predict(
                InferenceInput(
                    sequences={s.sequence_type: s.asset_id for s in series},
                    geometry={s.sequence_type: db.get(Asset, s.asset_id).geometry for s in series},
                    model_version="mock-v1",
                    is_synthetic=job.is_demo,
                )
            )
            db.add(
                Prediction(
                    project_id=job.project_id,
                    inference_job_id=job.id,
                    mask_asset_id=None,
                    provenance=result["provenance"],
                )
            )
            job.completed_at = now()
            state("completed", "Dry run complete. No AI result was produced.")
        except Exception:
            db.rollback()
            job = db.get(Job, job_id)
            job.status, job.error_code = "failed", "DEMO_PIPELINE_FAILED"
            job.status_message = (
                "Input validation or processing failed; inspect validated sequences and retry."
            )
            job.completed_at = now()
            db.add(
                TimelineEvent(
                    project_id=job.project_id,
                    study_id=job.study_id,
                    kind="job.failed",
                    detail={"job_id": job.id, "code": job.error_code},
                )
            )
            db.commit()


def dispatch(job_id):
    if settings().job_backend == "celery":
        process_job.delay(job_id)
    else:
        pool.submit(process_job, job_id)
