from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.base import Base


class PredictionJob(Base):
    __tablename__ = "prediction_jobs"
    __table_args__ = (
        Index("ix_prediction_jobs_model_status_created_at", "model_version_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"), nullable=False)
    dataset_version_id: Mapped[int | None] = mapped_column(ForeignKey("dataset_versions.id"), nullable=True)
    task_run_id: Mapped[int] = mapped_column(ForeignKey("task_runs.id"), nullable=False, unique=True)
    input_file_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    predict_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    result_summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    result_file_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    model_version: Mapped["ModelVersion"] = relationship(back_populates="prediction_jobs")
    dataset_version: Mapped["DatasetVersion | None"] = relationship(back_populates="prediction_jobs")
    task_run: Mapped["TaskRun"] = relationship(back_populates="prediction_job")
    prediction_points: Mapped[list["PredictionPoint"]] = relationship(back_populates="prediction_job")
