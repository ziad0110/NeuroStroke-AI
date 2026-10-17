"""Immutable research datasets, mask versions, reviews and recorded evaluations."""

from datetime import datetime
from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .models import TenantIdentity


class Subject(TenantIdentity, Base):
    __tablename__ = "subjects"
    code: Mapped[str] = mapped_column(String(80))
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_subject_code"),
        UniqueConstraint("project_id", "id", name="uq_subject_project_id"),
    )


class ModelDefinition(TenantIdentity, Base):
    __tablename__ = "model_definitions"
    name: Mapped[str] = mapped_column(String(120))
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_model_definition_name"),
        UniqueConstraint("project_id", "id", name="uq_model_definition_project_id"),
    )


class DataSource(TenantIdentity, Base):
    __tablename__ = "data_sources"
    name: Mapped[str] = mapped_column(String(160))
    public_url: Mapped[str] = mapped_column(String(1024))
    license_text: Mapped[str] = mapped_column(String(4000))
    permission_confirmed: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (UniqueConstraint("project_id", "id", name="uq_source_project_id"),)


class Dataset(TenantIdentity, Base):
    __tablename__ = "datasets"
    name: Mapped[str] = mapped_column(String(160))
    source_id: Mapped[str] = mapped_column(String(36))
    required_sequences: Mapped[list] = mapped_column(JSON)
    locked: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "source_id"],
            ["data_sources.project_id", "data_sources.id"],
            name="fk_dataset_source",
        ),
        UniqueConstraint("project_id", "id", name="uq_dataset_project_id"),
    )


class DatasetMember(TenantIdentity, Base):
    __tablename__ = "dataset_subjects"
    dataset_id: Mapped[str] = mapped_column(String(36))
    subject_id: Mapped[str] = mapped_column(String(36))
    split: Mapped[str] = mapped_column(String(8))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "dataset_id"], ["datasets.project_id", "datasets.id"], name="fk_member_dataset"
        ),
        ForeignKeyConstraint(
            ["project_id", "subject_id"], ["subjects.project_id", "subjects.id"], name="fk_member_subject"
        ),
        UniqueConstraint("project_id", "dataset_id", "subject_id", name="uq_dataset_subject"),
        CheckConstraint("split in ('train','val','test')", name="ck_dataset_split"),
    )


class DatasetCase(TenantIdentity, Base):
    __tablename__ = "dataset_cases"
    dataset_id: Mapped[str] = mapped_column(String(36))
    subject_id: Mapped[str] = mapped_column(String(36))
    study_id: Mapped[str] = mapped_column(String(36))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "dataset_id", "subject_id"],
            ["dataset_subjects.project_id", "dataset_subjects.dataset_id", "dataset_subjects.subject_id"],
            name="fk_case_subject_split",
        ),
        ForeignKeyConstraint(
            ["project_id", "subject_id", "study_id"],
            ["studies.project_id", "studies.subject_id", "studies.id"],
            name="fk_case_study_subject",
        ),
        UniqueConstraint("dataset_id", "study_id", name="uq_dataset_study"),
    )


class DatasetSnapshot(TenantIdentity, Base):
    __tablename__ = "dataset_snapshots"
    dataset_id: Mapped[str] = mapped_column(String(36))
    manifest: Mapped[dict] = mapped_column(JSON)
    sha256: Mapped[str] = mapped_column(String(64))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "dataset_id"], ["datasets.project_id", "datasets.id"], name="fk_snapshot_dataset"
        ),
        UniqueConstraint("project_id", "id", name="uq_snapshot_project_id"),
        UniqueConstraint("dataset_id", "sha256", name="uq_snapshot_content"),
    )


class Annotation(TenantIdentity, Base):
    __tablename__ = "annotations"
    study_id: Mapped[str] = mapped_column(String(36))
    title: Mapped[str] = mapped_column(String(160))
    assigned_to: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    revision: Mapped[int] = mapped_column(default=0)
    locked_for_review: Mapped[bool] = mapped_column(default=False)
    reference_asset_id: Mapped[str] = mapped_column(String(36))
    initial_mask_asset_id: Mapped[str | None] = mapped_column(String(36))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "study_id"], ["studies.project_id", "studies.id"], name="fk_annotation_study"
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "initial_mask_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_annotation_initial_mask",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "reference_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_annotation_reference_image",
        ),
        UniqueConstraint("project_id", "study_id", "id", name="uq_annotation_study_id"),
    )


class AnnotationVersion(TenantIdentity, Base):
    __tablename__ = "annotation_versions"
    study_id: Mapped[str] = mapped_column(String(36))
    annotation_id: Mapped[str] = mapped_column(String(36))
    number: Mapped[int] = mapped_column()
    mask_asset_id: Mapped[str] = mapped_column(String(36))
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(16), default="draft")
    method: Mapped[str] = mapped_column(String(16))
    client_edit_seconds: Mapped[int] = mapped_column(default=0)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_prediction_id: Mapped[str | None] = mapped_column(String(36))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "study_id", "annotation_id"],
            ["annotations.project_id", "annotations.study_id", "annotations.id"],
            name="fk_version_annotation",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "mask_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_version_mask",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "source_prediction_id"],
            ["predictions.project_id", "predictions.study_id", "predictions.id"],
            name="fk_version_prediction",
        ),
        UniqueConstraint("annotation_id", "number", name="uq_annotation_revision"),
        UniqueConstraint("project_id", "id", name="uq_version_project_id"),
        CheckConstraint("status in ('draft','submitted','approved','rejected')", name="ck_version_status"),
        CheckConstraint("method in ('manual','ai_assisted')", name="ck_version_method"),
        CheckConstraint("client_edit_seconds >= 0 and client_edit_seconds <= 86400", name="ck_edit_seconds"),
    )


class AnnotationReview(TenantIdentity, Base):
    __tablename__ = "annotation_reviews"
    version_id: Mapped[str] = mapped_column(String(36))
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    decision: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(2000))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "version_id"],
            ["annotation_versions.project_id", "annotation_versions.id"],
            name="fk_review_version",
        ),
        UniqueConstraint("version_id", name="uq_version_review"),
        CheckConstraint("decision in ('approved','rejected')", name="ck_review_decision"),
    )


class Comparison(TenantIdentity, Base):
    __tablename__ = "comparison_sessions"
    study_id: Mapped[str] = mapped_column(String(36))
    first_asset_id: Mapped[str] = mapped_column(String(36))
    second_asset_id: Mapped[str] = mapped_column(String(36))
    result: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "study_id", "first_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_comparison_first",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "second_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_comparison_second",
        ),
    )


class Evaluation(TenantIdentity, Base):
    __tablename__ = "evaluations"
    study_id: Mapped[str] = mapped_column(String(36))
    prediction_id: Mapped[str] = mapped_column(String(36))
    reference_version_id: Mapped[str] = mapped_column(String(36))
    snapshot_id: Mapped[str] = mapped_column(String(36))
    purpose: Mapped[str] = mapped_column(String(16))
    metrics: Mapped[dict] = mapped_column(JSON)
    provenance: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "study_id", "prediction_id"],
            ["predictions.project_id", "predictions.study_id", "predictions.id"],
            name="fk_evaluation_prediction",
        ),
        ForeignKeyConstraint(
            ["project_id", "reference_version_id"],
            ["annotation_versions.project_id", "annotation_versions.id"],
            name="fk_evaluation_reference",
        ),
        ForeignKeyConstraint(
            ["project_id", "snapshot_id"],
            ["dataset_snapshots.project_id", "dataset_snapshots.id"],
            name="fk_evaluation_snapshot",
        ),
    )


class Challenge(TenantIdentity, Base):
    __tablename__ = "challenge_runs"
    study_id: Mapped[str] = mapped_column(String(36))
    sequence: Mapped[str] = mapped_column(String(8))
    input_asset_id: Mapped[str] = mapped_column(String(36))
    variant_asset_id: Mapped[str] = mapped_column(String(36))
    parameters: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "study_id", "input_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_challenge_input",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "variant_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_challenge_variant",
        ),
    )


class ResearchReport(TenantIdentity, Base):
    __tablename__ = "reports"
    study_id: Mapped[str] = mapped_column(String(36))
    language: Mapped[str] = mapped_column(String(2))
    storage_key: Mapped[str] = mapped_column(String(512), unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    record: Mapped[dict] = mapped_column(JSON)
    template_version: Mapped[str] = mapped_column(String(24))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "study_id"], ["studies.project_id", "studies.id"], name="fk_report_study"
        ),
    )


class Experiment(TenantIdentity, Base):
    __tablename__ = "experiments"
    name: Mapped[str] = mapped_column(String(160))
    objective: Mapped[str | None] = mapped_column(String(1024))
    snapshot_id: Mapped[str] = mapped_column(String(36))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "snapshot_id"],
            ["dataset_snapshots.project_id", "dataset_snapshots.id"],
            name="fk_experiment_snapshot",
        ),
        UniqueConstraint("project_id", "id", name="uq_experiment_project_id"),
    )


class ExperimentRun(TenantIdentity, Base):
    __tablename__ = "experiment_runs"
    experiment_id: Mapped[str] = mapped_column(String(36))
    model_version_id: Mapped[str] = mapped_column(String(36))
    split: Mapped[str] = mapped_column(String(8), default="val")
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    code_commit: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="completed")
    aggregated_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    case_results: Mapped[list] = mapped_column(JSON, default=list)
    provenance: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "experiment_id"],
            ["experiments.project_id", "experiments.id"],
            name="fk_run_experiment",
        ),
        ForeignKeyConstraint(
            ["project_id", "model_version_id"],
            ["model_versions.project_id", "model_versions.id"],
            name="fk_run_model_version",
        ),
        UniqueConstraint("project_id", "id", name="uq_experiment_run_project_id"),
        CheckConstraint("split in ('val', 'test')", name="ck_experiment_run_split"),
    )


class PreprocessingRun(TenantIdentity, Base):
    __tablename__ = "preprocessing_runs"
    study_id: Mapped[str] = mapped_column(String(36))
    sequence: Mapped[str] = mapped_column(String(8))
    input_asset_id: Mapped[str] = mapped_column(String(36))
    output_asset_id: Mapped[str] = mapped_column(String(36))
    mask_asset_id: Mapped[str | None] = mapped_column(String(36))
    pipeline_name: Mapped[str] = mapped_column(String(80))
    pipeline_version: Mapped[str] = mapped_column(String(24), default="prep-v1")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    inverse_transform_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    qc_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="completed")
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "study_id", "input_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_prep_input_asset",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "output_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_prep_output_asset",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id"],
            ["studies.project_id", "studies.id"],
            name="fk_prep_study",
        ),
        UniqueConstraint("project_id", "id", name="uq_prep_run_project_id"),
    )


class TrustMapRun(TenantIdentity, Base):
    __tablename__ = "trustmap_runs"
    study_id: Mapped[str] = mapped_column(String(36))
    name: Mapped[str] = mapped_column(String(160))
    method: Mapped[str] = mapped_column(
        String(32)
    )  # 'ensemble_variance', 'temperature_scaling', 'entropy', 'mc_dropout'
    model_version_ids: Mapped[list] = mapped_column(JSON, default=list)
    reference_mask_asset_id: Mapped[str | None] = mapped_column(String(36))
    probability_asset_id: Mapped[str] = mapped_column(String(36))
    uncertainty_asset_id: Mapped[str] = mapped_column(String(36))
    temperature: Mapped[float] = mapped_column(Float, default=1.0)
    calibration_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    compartment_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    provenance: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="completed")
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "study_id", "probability_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_trustmap_probability",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id", "uncertainty_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_trustmap_uncertainty",
        ),
        ForeignKeyConstraint(
            ["project_id", "study_id"],
            ["studies.project_id", "studies.id"],
            name="fk_trustmap_study",
        ),
        UniqueConstraint("project_id", "id", name="uq_trustmap_run_project_id"),
        CheckConstraint("status in ('completed', 'failed')", name="ck_trustmap_status"),
    )


class TemporalAnalysis(TenantIdentity, Base):
    __tablename__ = "temporal_analyses"
    subject_id: Mapped[str] = mapped_column(String(36))
    baseline_study_id: Mapped[str] = mapped_column(String(36))
    followup_study_id: Mapped[str] = mapped_column(String(36))
    baseline_mask_asset_id: Mapped[str] = mapped_column(String(36))
    followup_mask_asset_id: Mapped[str] = mapped_column(String(36))
    evolution_map_asset_id: Mapped[str | None] = mapped_column(String(36))
    name: Mapped[str] = mapped_column(String(160))
    time_interval_days: Mapped[float | None] = mapped_column(Float)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    provenance: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(24), default="completed")
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "subject_id", "baseline_study_id"],
            ["studies.project_id", "studies.subject_id", "studies.id"],
            name="fk_temporal_baseline_study",
        ),
        ForeignKeyConstraint(
            ["project_id", "subject_id", "followup_study_id"],
            ["studies.project_id", "studies.subject_id", "studies.id"],
            name="fk_temporal_followup_study",
        ),
        ForeignKeyConstraint(
            ["project_id", "baseline_study_id", "baseline_mask_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_temporal_baseline_mask",
        ),
        ForeignKeyConstraint(
            ["project_id", "followup_study_id", "followup_mask_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_temporal_followup_mask",
        ),
        UniqueConstraint("project_id", "id", name="uq_temporal_analysis_project_id"),
        CheckConstraint("status in ('completed', 'failed', 'processing')", name="ck_temporal_status"),
    )

