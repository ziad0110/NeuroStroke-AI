"""preprocessing runs and inverse transform records

Revision ID: 5a91e48bc231
Revises: 4f82a938c1b2
Create Date: 2026-10-17 22:45:00.000000

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "5a91e48bc231"
down_revision = "4f82a938c1b2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "preprocessing_runs",
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("sequence", sa.String(length=8), nullable=False),
        sa.Column("input_asset_id", sa.String(length=36), nullable=False),
        sa.Column("output_asset_id", sa.String(length=36), nullable=False),
        sa.Column("mask_asset_id", sa.String(length=36), nullable=True),
        sa.Column("pipeline_name", sa.String(length=80), nullable=False),
        sa.Column("pipeline_version", sa.String(length=24), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("inverse_transform_metadata", sa.JSON(), nullable=False),
        sa.Column("qc_metrics", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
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
            name="fk_prep_input_asset",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id", "output_asset_id"],
            ["storage_assets.project_id", "storage_assets.study_id", "storage_assets.id"],
            name="fk_prep_output_asset",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "study_id"],
            ["studies.project_id", "studies.id"],
            name="fk_prep_study",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "id", name="uq_prep_run_project_id"),
    )

    with op.batch_alter_table("preprocessing_runs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_preprocessing_runs_project_id"), ["project_id"], unique=False)


def downgrade():
    with op.batch_alter_table("preprocessing_runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_preprocessing_runs_project_id"))

    op.drop_table("preprocessing_runs")
