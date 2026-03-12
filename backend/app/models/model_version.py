from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.base import Base


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("model_name", "version_no", name="uq_model_versions_name_version_no"),
        Index("ix_model_versions_type_status_created_at", "model_type", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    training_job_id: Mapped[int | None] = mapped_column(ForeignKey("training_jobs.id"), nullable=True)
    model_name: Mapped[str] = mapped_column(String(255), nullable=False)
    model_type: Mapped[str] = mapped_column(String(64), nullable=False)
    version_no: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    model_file_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    config_snapshot_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    train_metrics_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    framework: Mapped[str | None] = mapped_column(String(64), nullable=True)
    framework_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    training_job: Mapped["TrainingJob | None"] = relationship(
        back_populates="model_versions",
        foreign_keys=[training_job_id],
    )
    prediction_jobs: Mapped[list["PredictionJob"]] = relationship(back_populates="model_version")
    metrics: Mapped[list["ModelMetric"]] = relationship(
        "ModelMetric",
        back_populates="model_version",
        cascade="all, delete-orphan",
    )
