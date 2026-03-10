from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, PrimaryKeyConstraint, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.base import Base


class TimeSeriesPoint(Base):
    __tablename__ = "timeseries_points"
    __table_args__ = (
        PrimaryKeyConstraint("dataset_version_id", "ts", "series_key", name="pk_timeseries_points"),
        Index("ix_timeseries_points_dataset_ts_desc", "dataset_version_id", "ts"),
    )

    dataset_version_id: Mapped[int] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE"), nullable=False
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    series_key: Mapped[str] = mapped_column(String(255), nullable=False)
    values: Mapped[dict] = mapped_column(JSONB, nullable=False)
    tags: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ProcessedTimeSeriesPoint(Base):
    __tablename__ = "processed_timeseries_points"
    __table_args__ = (
        PrimaryKeyConstraint(
            "dataset_version_id",
            "ts",
            "series_key",
            "window_id",
            name="pk_processed_timeseries_points",
        ),
        Index("ix_processed_timeseries_points_dataset_ts_desc", "dataset_version_id", "ts"),
    )

    dataset_version_id: Mapped[int] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE"), nullable=False
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    series_key: Mapped[str] = mapped_column(String(255), nullable=False)
    values: Mapped[dict] = mapped_column(JSONB, nullable=False)
    window_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    split_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PredictionPoint(Base):
    __tablename__ = "prediction_points"
    __table_args__ = (
        PrimaryKeyConstraint("prediction_job_id", "ts", "series_key", name="pk_prediction_points"),
        Index("ix_prediction_points_job_ts_desc", "prediction_job_id", "ts"),
    )

    prediction_job_id: Mapped[int] = mapped_column(
        ForeignKey("prediction_jobs.id", ondelete="CASCADE"), nullable=False
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    series_key: Mapped[str] = mapped_column(String(255), nullable=False)
    predicted_value: Mapped[float] = mapped_column(Float, nullable=False)
    actual_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    prediction_job: Mapped["PredictionJob"] = relationship(back_populates="prediction_points")


class SystemMetric(Base):
    __tablename__ = "system_metrics"
    __table_args__ = (
        PrimaryKeyConstraint("metric_name", "ts", name="pk_system_metrics"),
        Index("ix_system_metrics_metric_ts_desc", "metric_name", "ts"),
    )

    metric_name: Mapped[str] = mapped_column(String(128), nullable=False)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    labels: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
