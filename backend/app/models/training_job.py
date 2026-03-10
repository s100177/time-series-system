from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.base import Base


class TrainingJob(Base):
    __tablename__ = "training_jobs"
    __table_args__ = (
        Index("ix_training_jobs_dataset_status_created_at", "dataset_version_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_version_id: Mapped[int] = mapped_column(ForeignKey("dataset_versions.id"), nullable=False)
    task_run_id: Mapped[int] = mapped_column(ForeignKey("task_runs.id"), nullable=False, unique=True)
    model_type: Mapped[str] = mapped_column(String(64), nullable=False)
    train_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    runtime_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="created", nullable=False)
    best_model_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("model_versions.id", use_alter=True, name="fk_training_jobs_best_model_version_id"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    dataset_version: Mapped["DatasetVersion"] = relationship(back_populates="training_jobs")
    task_run: Mapped["TaskRun"] = relationship(back_populates="training_job")
    model_versions: Mapped[list["ModelVersion"]] = relationship(
        back_populates="training_job", foreign_keys="ModelVersion.training_job_id"
    )
    best_model_version: Mapped["ModelVersion | None"] = relationship(
        foreign_keys=[best_model_version_id],
        post_update=True,
    )
