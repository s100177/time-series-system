"""Data quality reports for dataset assessment."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.base import Base

if TYPE_CHECKING:
    from app.models.dataset_version import DatasetVersion


class DataQualityReport(Base):
    """Data quality assessment reports.

    Stores quality metrics, detected issues, and recommendations
    for dataset versions.
    """

    __tablename__ = "data_quality_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_version_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("dataset_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    report_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="completeness/uniqueness/freshness/accuracy",
    )
    overall_score: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
        comment="0-1 quality score",
    )
    metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        comment="Detailed quality metrics",
    )
    issues: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        comment="Detected data quality issues",
    )
    recommendations: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        comment="Suggested fixes",
    )
    row_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Total rows analyzed",
    )
    analyzed_columns: Mapped[list[str] | None] = mapped_column(
        ARRAY(String),
        nullable=True,
        comment="Columns included in analysis",
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default="now()",
        nullable=False,
    )

    # Relationships
    dataset_version: Mapped["DatasetVersion"] = relationship(
        "DatasetVersion",
        back_populates="quality_reports",
    )

    __table_args__ = (
        Index(
            "ix_quality_reports_dataset",
            "dataset_version_id",
            "report_type",
            "created_at",
        ),
        Index(
            "ix_quality_reports_score",
            "dataset_version_id",
            "overall_score",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<DataQualityReport(id={self.id}, dataset_version_id={self.dataset_version_id}, "
            f"report_type={self.report_type}, score={self.overall_score})>"
        )
