from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.base import Base


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"
    __table_args__ = (
        UniqueConstraint("dataset_id", "version_no", name="uq_dataset_versions_dataset_version_no"),
        Index("ix_dataset_versions_dataset_status_created_at", "dataset_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="upload", nullable=False)
    raw_file_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    processed_file_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    time_column: Mapped[str] = mapped_column(String(128), nullable=False)
    target_columns: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    feature_columns: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(32), nullable=True)
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="uploaded", nullable=False)
    schema_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    preprocess_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    dataset: Mapped["Dataset"] = relationship(back_populates="versions", foreign_keys=[dataset_id])
    creator: Mapped["User | None"] = relationship(back_populates="dataset_versions_created")
    preprocess_jobs: Mapped[list["PreprocessJob"]] = relationship(back_populates="dataset_version")
    training_jobs: Mapped[list["TrainingJob"]] = relationship(back_populates="dataset_version")
    prediction_jobs: Mapped[list["PredictionJob"]] = relationship(back_populates="dataset_version")
    quality_reports: Mapped[list["DataQualityReport"]] = relationship(
        "DataQualityReport",
        back_populates="dataset_version",
        cascade="all, delete-orphan",
    )
