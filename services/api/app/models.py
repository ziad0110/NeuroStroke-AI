import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def uid():
    return str(uuid.uuid4())


def now():
    return datetime.now(UTC)


class Identity:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class User(Identity, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(255), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str | None] = mapped_column(String(512))
    is_active: Mapped[bool] = mapped_column(default=True)
    session_version: Mapped[int] = mapped_column(default=0, server_default="0")


class Project(Identity, Base):
    __tablename__ = "projects"
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    is_demo: Mapped[bool] = mapped_column(default=False)


class Membership(Base):
    __tablename__ = "project_memberships"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(24))
    __table_args__ = (
        CheckConstraint("role in ('admin','ml_engineer','researcher','annotator','reviewer','viewer')"),
    )


class TenantIdentity(Identity):
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)


class Study(TenantIdentity, Base):
    __tablename__ = "studies"
    study_code: Mapped[str] = mapped_column(String(80))
    subject_code: Mapped[str] = mapped_column(String(80))
    subject_id: Mapped[str | None] = mapped_column(String(36))
    is_demo: Mapped[bool] = mapped_column(default=False)
    qc_status: Mapped[str] = mapped_column(String(16), default="pending")
    archived: Mapped[bool] = mapped_column(default=False)
    __table_args__ = (
        UniqueConstraint("project_id", "study_code"),
        UniqueConstraint("project_id", "id"),
        UniqueConstraint("project_id", "subject_id", "id", name="uq_study_subject_id"),
        ForeignKeyConstraint(
            ["project_id", "subject_id"], ["subjects.project_id", "subjects.id"], name="fk_study_subject"
        ),
    )


class Asset(TenantIdentity, Base):
    __tablename__ = "storage_assets"
    study_id: Mapped[str] = mapped_column(String(36))
    storage_key: Mapped[str] = mapped_column(String(512), unique=True)
    purpose: Mapped[str] = mapped_column(String(32), default="raw_image")
    sequence: Mapped[str] = mapped_column(String(8))
    size_bytes: Mapped[int] = mapped_column(default=0)
    sha256: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    geometry: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "study_id"], ["studies.project_id", "studies.id"]),
        UniqueConstraint("project_id", "id"),
        UniqueConstraint("project_id", "study_id", "id", name="uq_asset_study_id"),
        CheckConstraint("size_bytes >= 0"),
    )


class Series(TenantIdentity, Base):
    __tablename__ = "image_series"
    study_id: Mapped[str] = mapped_column(String(36))
    asset_id: Mapped[str] = mapped_column(String(36))
    sequence_type: Mapped[str] = mapped_column(String(8))
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "study_id"], ["studies.project_id", "studies.id"]),
        ForeignKeyConstraint(["project_id", "asset_id"], ["storage_assets.project_id", "storage_assets.id"]),
        UniqueConstraint("study_id", "sequence_type"),
        CheckConstraint("sequence_type in ('DWI','ADC','FLAIR')"),
    )


class ModelVersion(TenantIdentity, Base):
    __tablename__ = "model_versions"
    name: Mapped[str] = mapped_column(String(120))
    version: Mapped[str] = mapped_column(String(32))
    model_id: Mapped[str | None] = mapped_column(String(36))
    adapter: Mapped[str] = mapped_column(String(16))
    required_sequences: Mapped[list] = mapped_column(JSON, default=list)
    preprocessing: Mapped[dict] = mapped_column(JSON, default=dict)
    weights_asset_id: Mapped[str | None] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(16), default="draft", server_default="draft")
    profile: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    weights_sha256: Mapped[str | None] = mapped_column(String(64))
    weights_key: Mapped[str | None] = mapped_column(String(512))
    weights_bytes: Mapped[int] = mapped_column(default=0, server_default="0")
    source_revision: Mapped[str | None] = mapped_column(String(128))
    environment: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", name="fk_model_created_by"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "model_id"],
            ["model_definitions.project_id", "model_definitions.id"],
            name="fk_model_definition",
        ),
        UniqueConstraint("project_id", "id"),
        UniqueConstraint("project_id", "name", "version", name="uq_model_version_name"),
    )


class Job(TenantIdentity, Base):
    __tablename__ = "inference_jobs"
    study_id: Mapped[str] = mapped_column(String(36))
    model_version_id: Mapped[str] = mapped_column(String(36))
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    status_message: Mapped[str | None] = mapped_column(String(256))
    error_code: Mapped[str | None] = mapped_column(String(64))
    is_demo: Mapped[bool] = mapped_column(default=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str | None] = mapped_column(String(96))
    request_hash: Mapped[str | None] = mapped_column(String(64))
    claim_token: Mapped[str | None] = mapped_column(String(36))
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_dispatch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "study_id"], ["studies.project_id", "studies.id"]),
        ForeignKeyConstraint(
            ["project_id", "model_version_id"], ["model_versions.project_id", "model_versions.id"]
        ),
        UniqueConstraint("project_id", "id"),
        UniqueConstraint("project_id", "study_id", "id", name="uq_job_study_id"),
        UniqueConstraint("project_id", "requested_by", "idempotency_key", name="uq_job_idempotency"),
        Index(
            "uq_live_study_job",
            "study_id",
            unique=True,
            sqlite_where=text("status in ('queued','validating','preprocessing','running','postprocessing')"),
            postgresql_where=text(
                "status in ('queued','validating','preprocessing','running','postprocessing')"
            ),
        ),
        CheckConstraint(
            "status in ('queued','validating','preprocessing','running','postprocessing','completed','failed')"
        ),
        Index("idx_job_study_created", "study_id", "created_at"),
    )


class Prediction(TenantIdentity, Base):
    __tablename__ = "predictions"
    inference_job_id: Mapped[str] = mapped_column(String(36), unique=True)
    mask_asset_id: Mapped[str | None] = mapped_column(String(36))
    provenance: Mapped[dict] = mapped_column(JSON, default=dict)
    study_id: Mapped[str] = mapped_column(String(36))
    probability_asset_id: Mapped[str | None] = mapped_column(String(36))
    source: Mapped[str] = mapped_column(String(32), default="mock", server_default="mock")
    __table_args__ = (
        UniqueConstraint("project_id", "study_id", "id", name="uq_prediction_study_id"),
        ForeignKeyConstraint(
            ["project_id", "inference_job_id"], ["inference_jobs.project_id", "inference_jobs.id"]
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "inference_job_id"],
            ["inference_jobs.project_id", "inference_jobs.study_id", "inference_jobs.id"],
            name="fk_prediction_study_job",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "mask_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_prediction_study_mask",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "probability_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_prediction_study_probability",
        ),
        ForeignKeyConstraint(
            ["project_id", "mask_asset_id"], ["storage_assets.project_id", "storage_assets.id"]
        ),
    )


class Measurement(TenantIdentity, Base):
    __tablename__ = "lesion_measurements"
    mask_asset_id: Mapped[str] = mapped_column(String(36), unique=True)
    pipeline_version: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(32))
    values: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "mask_asset_id"], ["storage_assets.project_id", "storage_assets.id"]
        ),
    )


class TimelineEvent(TenantIdentity, Base):
    __tablename__ = "timeline_events"
    study_id: Mapped[str] = mapped_column(String(36))
    kind: Mapped[str] = mapped_column(String(64))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (ForeignKeyConstraint(["project_id", "study_id"], ["studies.project_id", "studies.id"]),)


class Audit(Identity, Base):
    __tablename__ = "audit_logs"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[str] = mapped_column(String(36))
    detail: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"
    name: Mapped[str] = mapped_column(String(24), primary_key=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


from . import research_models  # noqa: E402,F401
