"""initial_schema

Revision ID: 20260310_0001
Revises:
Create Date: 2026-03-10 00:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20260310_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="user"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role_created_at", "users", ["role", "created_at"], unique=False)

    op.create_table(
        "task_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_type", sa.String(length=64), nullable=False),
        sa.Column("business_type", sa.String(length=64), nullable=False),
        sa.Column("business_id", sa.Integer(), nullable=True),
        sa.Column("queue_name", sa.String(length=64), nullable=True),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="created"),
        sa.Column("progress", sa.Float(), nullable=False, server_default="0"),
        sa.Column("input_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("result_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("worker_name", sa.String(length=128), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("requested_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("celery_task_id", name="uq_task_runs_celery_task_id"),
    )
    op.create_index("ix_task_runs_type_status_created_at", "task_runs", ["task_type", "status", "created_at"])

    op.create_table(
        "datasets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("owner_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("current_version_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_datasets_name", "datasets", ["name"], unique=False)
    op.create_index("ix_datasets_owner_id", "datasets", ["owner_id"], unique=False)
    op.create_index("ix_datasets_status_created_at", "datasets", ["status", "created_at"], unique=False)

    op.create_table(
        "dataset_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False, server_default="upload"),
        sa.Column("raw_file_uri", sa.String(length=512), nullable=True),
        sa.Column("processed_file_uri", sa.String(length=512), nullable=True),
        sa.Column("time_column", sa.String(length=128), nullable=False),
        sa.Column("target_columns", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("feature_columns", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("frequency", sa.String(length=32), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="uploaded"),
        sa.Column("schema_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("preprocess_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "version_no", name="uq_dataset_versions_dataset_version_no"),
    )
    op.create_index(
        "ix_dataset_versions_dataset_status_created_at",
        "dataset_versions",
        ["dataset_id", "status", "created_at"],
        unique=False,
    )

    op.create_foreign_key(
        "fk_datasets_current_version_id",
        "datasets",
        "dataset_versions",
        ["current_version_id"],
        ["id"],
    )

    op.create_table(
        "training_jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dataset_version_id", sa.Integer(), nullable=False),
        sa.Column("task_run_id", sa.Integer(), nullable=False),
        sa.Column("model_type", sa.String(length=64), nullable=False),
        sa.Column("train_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("runtime_config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="created"),
        sa.Column("best_model_version_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["dataset_version_id"], ["dataset_versions.id"]),
        sa.ForeignKeyConstraint(["task_run_id"], ["task_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_run_id"),
    )
    op.create_index(
        "ix_training_jobs_dataset_status_created_at",
        "training_jobs",
        ["dataset_version_id", "status", "created_at"],
        unique=False,
    )

    op.create_table(
        "model_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("training_job_id", sa.Integer(), nullable=True),
        sa.Column("model_name", sa.String(length=255), nullable=False),
        sa.Column("model_type", sa.String(length=64), nullable=False),
        sa.Column("version_no", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("model_file_uri", sa.String(length=512), nullable=True),
        sa.Column("config_snapshot_uri", sa.String(length=512), nullable=True),
        sa.Column("train_metrics_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("framework", sa.String(length=64), nullable=True),
        sa.Column("framework_version", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["training_job_id"], ["training_jobs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_name", "version_no", name="uq_model_versions_name_version_no"),
    )
    op.create_index(
        "ix_model_versions_type_status_created_at",
        "model_versions",
        ["model_type", "status", "created_at"],
        unique=False,
    )

    op.create_foreign_key(
        "fk_training_jobs_best_model_version_id",
        "training_jobs",
        "model_versions",
        ["best_model_version_id"],
        ["id"],
    )

    op.create_table(
        "preprocess_jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dataset_version_id", sa.Integer(), nullable=False),
        sa.Column("task_run_id", sa.Integer(), nullable=False),
        sa.Column("config_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("output_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="created"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["dataset_version_id"], ["dataset_versions.id"]),
        sa.ForeignKeyConstraint(["task_run_id"], ["task_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_run_id"),
    )
    op.create_index("ix_preprocess_jobs_status_started_at", "preprocess_jobs", ["status", "started_at"])

    op.create_table(
        "prediction_jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("model_version_id", sa.Integer(), nullable=False),
        sa.Column("dataset_version_id", sa.Integer(), nullable=True),
        sa.Column("task_run_id", sa.Integer(), nullable=False),
        sa.Column("input_file_uri", sa.String(length=512), nullable=True),
        sa.Column("predict_config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("result_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("result_file_uri", sa.String(length=512), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["dataset_version_id"], ["dataset_versions.id"]),
        sa.ForeignKeyConstraint(["model_version_id"], ["model_versions.id"]),
        sa.ForeignKeyConstraint(["task_run_id"], ["task_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_run_id"),
    )
    op.create_index(
        "ix_prediction_jobs_model_status_created_at",
        "prediction_jobs",
        ["model_version_id", "status", "created_at"],
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_resource_action", "audit_logs", ["resource_type", "action"])
    op.create_index("ix_audit_logs_user_created_at", "audit_logs", ["user_id", "created_at"])

    op.create_table(
        "timeseries_points",
        sa.Column("dataset_version_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("series_key", sa.String(length=255), nullable=False),
        sa.Column("values", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tags", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["dataset_version_id"], ["dataset_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("dataset_version_id", "ts", "series_key", name="pk_timeseries_points"),
    )
    op.create_index(
        "ix_timeseries_points_dataset_ts_desc",
        "timeseries_points",
        ["dataset_version_id", "ts"],
        unique=False,
    )

    op.create_table(
        "processed_timeseries_points",
        sa.Column("dataset_version_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("series_key", sa.String(length=255), nullable=False),
        sa.Column("values", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("window_id", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("split_type", sa.String(length=16), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["dataset_version_id"], ["dataset_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint(
            "dataset_version_id",
            "ts",
            "series_key",
            "window_id",
            name="pk_processed_timeseries_points",
        ),
    )
    op.create_index(
        "ix_processed_timeseries_points_dataset_ts_desc",
        "processed_timeseries_points",
        ["dataset_version_id", "ts"],
        unique=False,
    )

    op.create_table(
        "prediction_points",
        sa.Column("prediction_job_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("series_key", sa.String(length=255), nullable=False),
        sa.Column("predicted_value", sa.Float(), nullable=False),
        sa.Column("actual_value", sa.Float(), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["prediction_job_id"], ["prediction_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("prediction_job_id", "ts", "series_key", name="pk_prediction_points"),
    )
    op.create_index("ix_prediction_points_job_ts_desc", "prediction_points", ["prediction_job_id", "ts"])

    op.create_table(
        "system_metrics",
        sa.Column("metric_name", sa.String(length=128), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("labels", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("metric_name", "ts", name="pk_system_metrics"),
    )
    op.create_index("ix_system_metrics_metric_ts_desc", "system_metrics", ["metric_name", "ts"])

    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
    op.execute("SELECT create_hypertable('timeseries_points', 'ts', if_not_exists => TRUE)")
    op.execute("SELECT create_hypertable('processed_timeseries_points', 'ts', if_not_exists => TRUE)")
    op.execute("SELECT create_hypertable('prediction_points', 'ts', if_not_exists => TRUE)")
    op.execute("SELECT create_hypertable('system_metrics', 'ts', if_not_exists => TRUE)")


def downgrade() -> None:
    op.drop_index("ix_system_metrics_metric_ts_desc", table_name="system_metrics")
    op.drop_table("system_metrics")

    op.drop_index("ix_prediction_points_job_ts_desc", table_name="prediction_points")
    op.drop_table("prediction_points")

    op.drop_index("ix_processed_timeseries_points_dataset_ts_desc", table_name="processed_timeseries_points")
    op.drop_table("processed_timeseries_points")

    op.drop_index("ix_timeseries_points_dataset_ts_desc", table_name="timeseries_points")
    op.drop_table("timeseries_points")

    op.drop_index("ix_audit_logs_user_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_resource_action", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_prediction_jobs_model_status_created_at", table_name="prediction_jobs")
    op.drop_table("prediction_jobs")

    op.drop_index("ix_preprocess_jobs_status_started_at", table_name="preprocess_jobs")
    op.drop_table("preprocess_jobs")

    op.drop_constraint("fk_training_jobs_best_model_version_id", "training_jobs", type_="foreignkey")
    op.drop_index("ix_model_versions_type_status_created_at", table_name="model_versions")
    op.drop_table("model_versions")

    op.drop_index("ix_training_jobs_dataset_status_created_at", table_name="training_jobs")
    op.drop_table("training_jobs")

    op.drop_constraint("fk_datasets_current_version_id", "datasets", type_="foreignkey")
    op.drop_index("ix_dataset_versions_dataset_status_created_at", table_name="dataset_versions")
    op.drop_table("dataset_versions")

    op.drop_index("ix_datasets_status_created_at", table_name="datasets")
    op.drop_index("ix_datasets_owner_id", table_name="datasets")
    op.drop_index("ix_datasets_name", table_name="datasets")
    op.drop_table("datasets")

    op.drop_index("ix_task_runs_type_status_created_at", table_name="task_runs")
    op.drop_table("task_runs")

    op.drop_index("ix_users_role_created_at", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
