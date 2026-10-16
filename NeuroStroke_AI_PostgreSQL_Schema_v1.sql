-- NeuroStroke AI - PostgreSQL research platform schema v1.0
-- Scope: Ischemic stroke lesion segmentation from MRI. Research use only.
-- PostgreSQL 15+ recommended. Apply to an EMPTY project database after review.
-- Volumetric medical files stay in private object storage; DB stores metadata/pointers.
-- Clinical diagnosis and treatment decision support are OUT OF SCOPE.

BEGIN;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1) Identity, multi-project membership and roles
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    purpose TEXT NOT NULL DEFAULT 'Ischemic stroke MRI lesion research',
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE project_memberships (
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('admin','ml_engineer','researcher','annotator','reviewer','viewer')),
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (project_id, user_id)
);

-- 2) Object storage and dataset provenance
CREATE TABLE storage_assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    storage_key TEXT NOT NULL UNIQUE, -- Never store signed URLs or raw PHI here
    original_format TEXT NOT NULL CHECK (original_format IN ('NIFTI','DICOM','NRRD','JSON','CSV','PNG','PDF','PT','ONNX','OTHER')),
    purpose TEXT NOT NULL CHECK (purpose IN ('raw_image','processed_image','mask','probability','model_weights','manifest','report','registration','other')),
    mime_type TEXT,
    size_bytes BIGINT CHECK (size_bytes IS NULL OR size_bytes >= 0),
    sha256 CHAR(64),
    is_deidentified BOOLEAN NOT NULL DEFAULT FALSE,
    geometry JSONB, -- dims, voxel spacing, affine, orientation; validated in application
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE data_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    source_url TEXT,
    license_name TEXT,
    license_url TEXT,
    access_policy TEXT NOT NULL DEFAULT 'review_required',
    permitted_use TEXT,
    approved_for_use BOOLEAN NOT NULL DEFAULT FALSE,
    approval_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, name)
);

CREATE TABLE datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    data_source_id UUID REFERENCES data_sources(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    description TEXT,
    split_strategy TEXT NOT NULL DEFAULT 'subject_level',
    is_locked BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, name, version)
);

-- 3) De-identified subject -> imaging exam -> MRI sequences
CREATE TABLE subjects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    pseudonym TEXT NOT NULL,
    extra_metadata JSONB NOT NULL DEFAULT '{}'::JSONB, -- approved nonidentifying research info only
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, pseudonym)
);

CREATE TABLE studies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    subject_id UUID NOT NULL REFERENCES subjects(id) ON DELETE RESTRICT,
    study_code TEXT NOT NULL,
    study_timepoint TEXT, -- baseline / followup (relative times preferred)
    deidentified_acquisition_date DATE,
    imaging_modality TEXT NOT NULL DEFAULT 'MRI' CHECK (imaging_modality = 'MRI'),
    qc_status TEXT NOT NULL DEFAULT 'pending' CHECK (qc_status IN ('pending','passed','warning','failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, study_code)
);

CREATE TABLE image_series (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id UUID NOT NULL REFERENCES studies(id) ON DELETE RESTRICT,
    sequence_type TEXT NOT NULL CHECK (sequence_type IN ('DWI','ADC','FLAIR','T1','OTHER')),
    series_label TEXT NOT NULL DEFAULT 'primary',
    asset_id UUID NOT NULL REFERENCES storage_assets(id) ON DELETE RESTRICT,
    registration_space TEXT,
    affine_metadata JSONB,
    qc_status TEXT NOT NULL DEFAULT 'pending' CHECK (qc_status IN ('pending','passed','warning','failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (study_id, sequence_type, series_label)
);

CREATE TABLE dataset_cases (
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE RESTRICT,
    study_id UUID NOT NULL REFERENCES studies(id) ON DELETE RESTRICT,
    split TEXT NOT NULL CHECK (split IN ('train','validation','test','unassigned')),
    added_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (dataset_id, study_id)
);

CREATE TABLE dataset_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE RESTRICT,
    snapshot_tag TEXT NOT NULL,
    manifest_asset_id UUID NOT NULL REFERENCES storage_assets(id) ON DELETE RESTRICT,
    manifest_sha256 CHAR(64) NOT NULL,
    case_counts JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (dataset_id, snapshot_tag)
);

CREATE TABLE image_quality_checks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id UUID NOT NULL REFERENCES studies(id) ON DELETE RESTRICT,
    check_name TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('pass','warning','fail')),
    details JSONB NOT NULL DEFAULT '{}'::JSONB,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE preprocessing_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id UUID NOT NULL REFERENCES studies(id) ON DELETE RESTRICT,
    pipeline_name TEXT NOT NULL,
    pipeline_version TEXT NOT NULL,
    configuration JSONB NOT NULL DEFAULT '{}'::JSONB,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','completed','failed','cancelled')),
    geometry_transform JSONB,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE preprocessing_outputs (
    preprocessing_run_id UUID NOT NULL REFERENCES preprocessing_runs(id) ON DELETE RESTRICT,
    sequence_type TEXT NOT NULL CHECK (sequence_type IN ('DWI','ADC','FLAIR','T1','OTHER')),
    asset_id UUID NOT NULL REFERENCES storage_assets(id) ON DELETE RESTRICT,
    PRIMARY KEY (preprocessing_run_id, sequence_type)
);

-- 4) Human annotations, segmentation masks and review history
CREATE TABLE annotations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    study_id UUID NOT NULL REFERENCES studies(id) ON DELETE RESTRICT,
    annotation_kind TEXT NOT NULL CHECK (annotation_kind IN ('reference','manual','model_corrected')),
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','in_review','approved','archived')),
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE annotation_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    annotation_id UUID NOT NULL REFERENCES annotations(id) ON DELETE RESTRICT,
    version_number INTEGER NOT NULL CHECK (version_number >= 1),
    mask_asset_id UUID NOT NULL REFERENCES storage_assets(id) ON DELETE RESTRICT,
    parent_version_id UUID REFERENCES annotation_versions(id) ON DELETE RESTRICT,
    origin_prediction_id UUID, -- linked via deferred FK after predictions table
    notes TEXT,
    lesion_volume_ml NUMERIC(14,4) CHECK (lesion_volume_ml IS NULL OR lesion_volume_ml >= 0),
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (annotation_id, version_number)
);

CREATE TABLE annotation_reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    annotation_version_id UUID NOT NULL REFERENCES annotation_versions(id) ON DELETE RESTRICT,
    reviewer_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    decision TEXT NOT NULL CHECK (decision IN ('approved','changes_requested','rejected')),
    comments TEXT,
    reviewed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5) AI model registry, reproducible experiments, inference
CREATE TABLE models (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    task_type TEXT NOT NULL DEFAULT 'ischemic_stroke_lesion_segmentation'
        CHECK (task_type = 'ischemic_stroke_lesion_segmentation'),
    architecture TEXT,
    framework TEXT,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, name)
);

CREATE TABLE model_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_id UUID NOT NULL REFERENCES models(id) ON DELETE RESTRICT,
    version TEXT NOT NULL,
    lifecycle_status TEXT NOT NULL DEFAULT 'experimental'
        CHECK (lifecycle_status IN ('experimental','candidate','approved_research','retired')),
    weights_asset_id UUID REFERENCES storage_assets(id) ON DELETE RESTRICT,
    required_sequences JSONB NOT NULL DEFAULT '["DWI","ADC","FLAIR"]'::JSONB,
    preprocessing_profile JSONB NOT NULL DEFAULT '{}'::JSONB,
    output_spec JSONB NOT NULL DEFAULT '{}'::JSONB,
    source_commit TEXT,
    environment_hash TEXT,
    training_snapshot_id UUID REFERENCES dataset_snapshots(id) ON DELETE RESTRICT,
    approved_by UUID REFERENCES users(id) ON DELETE SET NULL,
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (model_id, version)
);

CREATE TABLE experiments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    objective TEXT,
    evaluation_snapshot_id UUID NOT NULL REFERENCES dataset_snapshots(id) ON DELETE RESTRICT,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE experiment_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    experiment_id UUID NOT NULL REFERENCES experiments(id) ON DELETE RESTRICT,
    model_version_id UUID NOT NULL REFERENCES model_versions(id) ON DELETE RESTRICT,
    parameters JSONB NOT NULL DEFAULT '{}'::JSONB,
    code_commit TEXT,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','completed','failed','cancelled')),
    aggregated_metrics JSONB NOT NULL DEFAULT '{}'::JSONB,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE inference_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    study_id UUID NOT NULL REFERENCES studies(id) ON DELETE RESTRICT,
    model_version_id UUID NOT NULL REFERENCES model_versions(id) ON DELETE RESTRICT,
    preprocessing_run_id UUID REFERENCES preprocessing_runs(id) ON DELETE RESTRICT,
    experiment_run_id UUID REFERENCES experiment_runs(id) ON DELETE RESTRICT,
    requested_by UUID REFERENCES users(id) ON DELETE SET NULL,
    idempotency_key TEXT,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','validating','preprocessing','running','postprocessing','completed','failed','cancelled')),
    status_message TEXT,
    error_code TEXT,
    error_details JSONB NOT NULL DEFAULT '{}'::JSONB,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    UNIQUE (project_id, idempotency_key)
);

CREATE TABLE predictions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    inference_job_id UUID NOT NULL UNIQUE REFERENCES inference_jobs(id) ON DELETE RESTRICT,
    mask_asset_id UUID NOT NULL REFERENCES storage_assets(id) ON DELETE RESTRICT,
    probability_asset_id UUID REFERENCES storage_assets(id) ON DELETE RESTRICT,
    lesion_volume_ml NUMERIC(14,4) CHECK (lesion_volume_ml IS NULL OR lesion_volume_ml >= 0),
    lesion_components INTEGER CHECK (lesion_components IS NULL OR lesion_components >= 0),
    postprocessing JSONB NOT NULL DEFAULT '{}'::JSONB,
    warnings JSONB NOT NULL DEFAULT '[]'::JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE annotation_versions
    ADD CONSTRAINT annotation_versions_origin_prediction_fk
    FOREIGN KEY (origin_prediction_id) REFERENCES predictions(id) ON DELETE RESTRICT;

CREATE TABLE evaluations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    prediction_id UUID NOT NULL REFERENCES predictions(id) ON DELETE RESTRICT,
    reference_annotation_version_id UUID NOT NULL REFERENCES annotation_versions(id) ON DELETE RESTRICT,
    experiment_run_id UUID REFERENCES experiment_runs(id) ON DELETE RESTRICT,
    metric_pipeline_version TEXT NOT NULL,
    dice NUMERIC(8,6) CHECK (dice IS NULL OR (dice BETWEEN 0 AND 1)),
    iou NUMERIC(8,6) CHECK (iou IS NULL OR (iou BETWEEN 0 AND 1)),
    precision_score NUMERIC(8,6) CHECK (precision_score IS NULL OR (precision_score BETWEEN 0 AND 1)),
    recall_score NUMERIC(8,6) CHECK (recall_score IS NULL OR (recall_score BETWEEN 0 AND 1)),
    hd95_mm NUMERIC(12,4) CHECK (hd95_mm IS NULL OR hd95_mm >= 0),
    lesion_f1 NUMERIC(8,6) CHECK (lesion_f1 IS NULL OR (lesion_f1 BETWEEN 0 AND 1)),
    additional_metrics JSONB NOT NULL DEFAULT '{}'::JSONB,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6) Longitudinal/model comparisons, reports and auditability
CREATE TABLE comparison_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    comparison_type TEXT NOT NULL CHECK (comparison_type IN ('same_scan_models','longitudinal','prediction_vs_reference')),
    first_study_id UUID NOT NULL REFERENCES studies(id) ON DELETE RESTRICT,
    second_study_id UUID REFERENCES studies(id) ON DELETE RESTRICT,
    first_prediction_id UUID REFERENCES predictions(id) ON DELETE RESTRICT,
    second_prediction_id UUID REFERENCES predictions(id) ON DELETE RESTRICT,
    registration_asset_id UUID REFERENCES storage_assets(id) ON DELETE RESTRICT,
    validity_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (validity_status IN ('pending','comparable','not_comparable','review_required')),
    comparison_results JSONB NOT NULL DEFAULT '{}'::JSONB,
    notes TEXT,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    study_id UUID REFERENCES studies(id) ON DELETE RESTRICT,
    prediction_id UUID REFERENCES predictions(id) ON DELETE RESTRICT,
    evaluation_id UUID REFERENCES evaluations(id) ON DELETE RESTRICT,
    comparison_session_id UUID REFERENCES comparison_sessions(id) ON DELETE RESTRICT,
    report_kind TEXT NOT NULL CHECK (report_kind IN ('case_analysis','model_evaluation','dataset_quality','comparison')),
    CHECK (report_kind <> 'case_analysis' OR study_id IS NOT NULL),
    language_code TEXT NOT NULL DEFAULT 'ar' CHECK (language_code IN ('ar','en')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','generated','failed')),
    report_asset_id UUID REFERENCES storage_assets(id) ON DELETE RESTRICT,
    generated_by UUID REFERENCES users(id) ON DELETE SET NULL,
    generated_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID REFERENCES projects(id) ON DELETE RESTRICT,
    actor_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id UUID,
    trace_id TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::JSONB, -- avoid personal/medical file contents in audit fields
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7) Workload-oriented indexes
CREATE INDEX idx_assets_project ON storage_assets(project_id, created_at DESC);
CREATE INDEX idx_studies_subject ON studies(subject_id, created_at DESC);
CREATE INDEX idx_studies_project_qc ON studies(project_id, qc_status, created_at DESC);
CREATE INDEX idx_image_series_study ON image_series(study_id, sequence_type);
CREATE INDEX idx_dataset_cases_split ON dataset_cases(dataset_id, split);
CREATE INDEX idx_annotations_study ON annotations(study_id, status);
CREATE INDEX idx_annotation_versions_annotation ON annotation_versions(annotation_id, version_number DESC);
CREATE INDEX idx_model_versions_lifecycle ON model_versions(model_id, lifecycle_status);
CREATE INDEX idx_preprocessing_study_status ON preprocessing_runs(study_id, status);
CREATE INDEX idx_inference_jobs_project_status ON inference_jobs(project_id, status, requested_at DESC);
CREATE INDEX idx_inference_jobs_study ON inference_jobs(study_id, requested_at DESC);
CREATE INDEX idx_experiment_runs_experiment ON experiment_runs(experiment_id, created_at DESC);
CREATE INDEX idx_evaluations_prediction ON evaluations(prediction_id);
CREATE INDEX idx_reports_project_created ON reports(project_id, created_at DESC);
CREATE INDEX idx_audit_project_created ON audit_logs(project_id, created_at DESC);

COMMIT;

-- IMPORTANT IMPLEMENTATION CONTROLS (enforce in API/services and with future triggers):
-- * Verify all cross-table references belong to the same project/tenant.
-- * Lock dataset snapshots, prohibit subject-level split leakage (including across sessions).
-- * Only approved annotations count as ground truth; reviewers cannot self-approve if policy forbids it.
-- * Read/write private storage with short-lived signed access; check project authorization.
-- * Store MRI geometry (shape, spacing, affine) and transform provenance; masks must align.
-- * Metrics only after aligning prediction/ref to the SAME voxel grid & space.
-- * Implement role-based authorization, validation, logging, rate limits, secure backups,
--   migrations and retention/deletion policies before external/real-world deployment.
