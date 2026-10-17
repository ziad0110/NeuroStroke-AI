"""research subjects frozen datasets immutable annotations and evidence records"""

from alembic import op
import sqlalchemy as sa

revision = "03bf9a855a11"
down_revision = "2ddd8d0ca423"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "data_sources",
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("public_url", sa.String(length=1024), nullable=False),
        sa.Column("license_text", sa.String(length=4000), nullable=False),
        sa.Column("permission_confirmed", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "id", name="uq_source_project_id"),
    )

    with op.batch_alter_table("data_sources", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_data_sources_project_id"), ["project_id"], unique=False)

    op.create_table(
        "model_definitions",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "id", name="uq_model_definition_project_id"),
        sa.UniqueConstraint("project_id", "name", name="uq_model_definition_name"),
    )

    with op.batch_alter_table("model_definitions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_model_definitions_project_id"), ["project_id"], unique=False)

    op.create_table(
        "subjects",
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "code", name="uq_subject_code"),
        sa.UniqueConstraint("project_id", "id", name="uq_subject_project_id"),
    )

    with op.batch_alter_table("subjects", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_subjects_project_id"), ["project_id"], unique=False)

    with op.batch_alter_table("model_versions", schema=None) as batch_op:
        batch_op.add_column(sa.Column("model_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_model_definition", "model_definitions", ["project_id", "model_id"], ["project_id", "id"]
        )

    with op.batch_alter_table("predictions", schema=None) as batch_op:
        batch_op.create_unique_constraint("uq_prediction_study_id", ["project_id", "study_id", "id"])

    with op.batch_alter_table("studies", schema=None) as batch_op:
        batch_op.add_column(sa.Column("subject_id", sa.String(length=36), nullable=True))
        batch_op.create_unique_constraint("uq_study_subject_id", ["project_id", "subject_id", "id"])
        batch_op.create_foreign_key(
            "fk_study_subject", "subjects", ["project_id", "subject_id"], ["project_id", "id"]
        )

    op.create_table(
        "datasets",
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("required_sequences", sa.JSON(), nullable=False),
        sa.Column("locked", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "source_id"],
            ["data_sources.project_id", "data_sources.id"],
            name="fk_dataset_source",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "id", name="uq_dataset_project_id"),
    )

    with op.batch_alter_table("datasets", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_datasets_project_id"), ["project_id"], unique=False)

    op.create_table(
        "dataset_snapshots",
        sa.Column("dataset_id", sa.String(length=36), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "dataset_id"], ["datasets.project_id", "datasets.id"], name="fk_snapshot_dataset"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "sha256", name="uq_snapshot_content"),
        sa.UniqueConstraint("project_id", "id", name="uq_snapshot_project_id"),
    )

    with op.batch_alter_table("dataset_snapshots", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_dataset_snapshots_project_id"), ["project_id"], unique=False)

    op.create_table(
        "dataset_subjects",
        sa.Column("dataset_id", sa.String(length=36), nullable=False),
        sa.Column("subject_id", sa.String(length=36), nullable=False),
        sa.Column("split", sa.String(length=8), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("split in ('train','val','test')", name="ck_dataset_split"),
        sa.ForeignKeyConstraint(
            ["project_id", "dataset_id"], ["datasets.project_id", "datasets.id"], name="fk_member_dataset"
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "subject_id"], ["subjects.project_id", "subjects.id"], name="fk_member_subject"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "dataset_id", "subject_id", name="uq_dataset_subject"),
    )

    with op.batch_alter_table("dataset_subjects", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_dataset_subjects_project_id"), ["project_id"], unique=False)

    op.create_table(
        "reports",
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("language", sa.String(length=2), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("record", sa.JSON(), nullable=False),
        sa.Column("template_version", sa.String(length=24), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id"], ["studies.project_id", "studies.id"], name="fk_report_study"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )

    with op.batch_alter_table("reports", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_reports_project_id"), ["project_id"], unique=False)

    op.create_table(
        "annotations",
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("assigned_to", sa.String(length=36), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("locked_for_review", sa.Boolean(), nullable=False),
        sa.Column("reference_asset_id", sa.String(length=36), nullable=False),
        sa.Column("initial_mask_asset_id", sa.String(length=36), nullable=True),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_to"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "initial_mask_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_annotation_initial_mask",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "reference_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_annotation_reference_image",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id"], ["studies.project_id", "studies.id"], name="fk_annotation_study"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "study_id", "id", name="uq_annotation_study_id"),
    )

    with op.batch_alter_table("annotations", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_annotations_project_id"), ["project_id"], unique=False)

    op.create_table(
        "challenge_runs",
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("sequence", sa.String(length=8), nullable=False),
        sa.Column("input_asset_id", sa.String(length=36), nullable=False),
        sa.Column("variant_asset_id", sa.String(length=36), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "input_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_challenge_input",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "variant_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_challenge_variant",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    with op.batch_alter_table("challenge_runs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_challenge_runs_project_id"), ["project_id"], unique=False)

    op.create_table(
        "comparison_sessions",
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("first_asset_id", sa.String(length=36), nullable=False),
        sa.Column("second_asset_id", sa.String(length=36), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "first_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_comparison_first",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "second_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_comparison_second",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    with op.batch_alter_table("comparison_sessions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_comparison_sessions_project_id"), ["project_id"], unique=False)

    op.create_table(
        "dataset_cases",
        sa.Column("dataset_id", sa.String(length=36), nullable=False),
        sa.Column("subject_id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "dataset_id", "subject_id"],
            ["dataset_subjects.project_id", "dataset_subjects.dataset_id", "dataset_subjects.subject_id"],
            name="fk_case_subject_split",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "subject_id", "study_id"],
            ["studies.project_id", "studies.subject_id", "studies.id"],
            name="fk_case_study_subject",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "study_id", name="uq_dataset_study"),
    )

    with op.batch_alter_table("dataset_cases", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_dataset_cases_project_id"), ["project_id"], unique=False)

    op.create_table(
        "annotation_versions",
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("annotation_id", sa.String(length=36), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("mask_asset_id", sa.String(length=36), nullable=False),
        sa.Column("author_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("method", sa.String(length=16), nullable=False),
        sa.Column("client_edit_seconds", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_prediction_id", sa.String(length=36), nullable=True),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("method in ('manual','ai_assisted')", name="ck_version_method"),
        sa.CheckConstraint("status in ('draft','submitted','approved','rejected')", name="ck_version_status"),
        sa.CheckConstraint(
            "client_edit_seconds >= 0 and client_edit_seconds <= 86400", name="ck_edit_seconds"
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "annotation_id"],
            ["annotations.project_id", "annotations.study_id", "annotations.id"],
            name="fk_version_annotation",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "mask_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_version_mask",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "source_prediction_id"],
            ["predictions.project_id", "predictions.study_id", "predictions.id"],
            name="fk_version_prediction",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("annotation_id", "number", name="uq_annotation_revision"),
        sa.UniqueConstraint("project_id", "id", name="uq_version_project_id"),
    )

    with op.batch_alter_table("annotation_versions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_annotation_versions_project_id"), ["project_id"], unique=False)

    op.create_table(
        "annotation_reviews",
        sa.Column("version_id", sa.String(length=36), nullable=False),
        sa.Column("reviewer_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.String(length=2000), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decision in ('approved','rejected')", name="ck_review_decision"),
        sa.ForeignKeyConstraint(
            ["project_id", "version_id"],
            ["annotation_versions.project_id", "annotation_versions.id"],
            name="fk_review_version",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id", name="uq_version_review"),
    )

    with op.batch_alter_table("annotation_reviews", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_annotation_reviews_project_id"), ["project_id"], unique=False)

    op.create_table(
        "evaluations",
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("prediction_id", sa.String(length=36), nullable=False),
        sa.Column("reference_version_id", sa.String(length=36), nullable=False),
        sa.Column("snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("purpose", sa.String(length=16), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "reference_version_id"],
            ["annotation_versions.project_id", "annotation_versions.id"],
            name="fk_evaluation_reference",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "snapshot_id"],
            ["dataset_snapshots.project_id", "dataset_snapshots.id"],
            name="fk_evaluation_snapshot",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "prediction_id"],
            ["predictions.project_id", "predictions.study_id", "predictions.id"],
            name="fk_evaluation_prediction",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    with op.batch_alter_table("evaluations", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_evaluations_project_id"), ["project_id"], unique=False)

    # Stable UUID hex identifiers let offline PostgreSQL SQL remain executable.
    # MD5 is used only as a deterministic identifier, never as an integrity checksum.
    if op.get_bind().dialect.name == "sqlite":
        import hashlib

        op.get_bind().connection.driver_connection.create_function(
            "md5", 1, lambda value: hashlib.md5(value.encode(), usedforsecurity=False).hexdigest()
        )
    op.execute(
        "INSERT INTO subjects(id,created_at,project_id,code) SELECT md5(project_id || ':subject:' || subject_code), MIN(created_at), project_id, subject_code FROM studies GROUP BY project_id,subject_code"
    )
    op.execute(
        "UPDATE studies SET subject_id=(SELECT id FROM subjects WHERE subjects.project_id=studies.project_id AND subjects.code=studies.subject_code)"
    )
    op.execute(
        "INSERT INTO model_definitions(id,created_at,project_id,name) SELECT md5(project_id || ':model:' || name), MIN(created_at), project_id, name FROM model_versions GROUP BY project_id,name"
    )
    op.execute(
        "UPDATE model_versions SET model_id=(SELECT id FROM model_definitions WHERE model_definitions.project_id=model_versions.project_id AND model_definitions.name=model_versions.name)"
    )


def downgrade():
    with op.batch_alter_table("evaluations", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_evaluations_project_id"))

    op.drop_table("evaluations")

    with op.batch_alter_table("annotation_reviews", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_annotation_reviews_project_id"))

    op.drop_table("annotation_reviews")

    with op.batch_alter_table("annotation_versions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_annotation_versions_project_id"))

    op.drop_table("annotation_versions")

    with op.batch_alter_table("dataset_cases", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_dataset_cases_project_id"))

    op.drop_table("dataset_cases")

    with op.batch_alter_table("comparison_sessions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_comparison_sessions_project_id"))

    op.drop_table("comparison_sessions")

    with op.batch_alter_table("challenge_runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_challenge_runs_project_id"))

    op.drop_table("challenge_runs")

    with op.batch_alter_table("annotations", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_annotations_project_id"))

    op.drop_table("annotations")

    with op.batch_alter_table("reports", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_reports_project_id"))

    op.drop_table("reports")

    with op.batch_alter_table("dataset_subjects", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_dataset_subjects_project_id"))

    op.drop_table("dataset_subjects")

    with op.batch_alter_table("dataset_snapshots", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_dataset_snapshots_project_id"))

    op.drop_table("dataset_snapshots")

    with op.batch_alter_table("datasets", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_datasets_project_id"))

    op.drop_table("datasets")

    with op.batch_alter_table("studies", schema=None) as batch_op:
        batch_op.drop_constraint("fk_study_subject", type_="foreignkey")
        batch_op.drop_constraint("uq_study_subject_id", type_="unique")
        batch_op.drop_column("subject_id")

    with op.batch_alter_table("predictions", schema=None) as batch_op:
        batch_op.drop_constraint("uq_prediction_study_id", type_="unique")

    with op.batch_alter_table("model_versions", schema=None) as batch_op:
        batch_op.drop_constraint("fk_model_definition", type_="foreignkey")
        batch_op.drop_column("model_id")

    with op.batch_alter_table("subjects", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_subjects_project_id"))

    op.drop_table("subjects")

    with op.batch_alter_table("model_definitions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_model_definitions_project_id"))

    op.drop_table("model_definitions")

    with op.batch_alter_table("data_sources", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_data_sources_project_id"))

    op.drop_table("data_sources")
