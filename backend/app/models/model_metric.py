"""Model metrics for tracking evaluation results over time."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.base import Base

if TYPE_CHECKING:
    from app.models.model_version import ModelVersion


class ModelMetric(Base):
    """Model evaluation metrics.

    Tracks metrics like MSE, MAE, MAPE, RMSE across training epochs
    and evaluation splits (train/val/test).
    """

    __tablename__ = "model_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_version_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("model_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    metric_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    split_type: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        comment="train/val/test",
    )
    epoch: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Training epoch when metric was recorded",
    )
    labels: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        comment="Additional labels/tags",
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default="now()",
        nullable=False,
    )

    # Relationships
    model_version: Mapped["ModelVersion"] = relationship(
        "ModelVersion",
        back_populates="metrics",
    )

    __table_args__ = (
        Index(
            "ix_model_metrics_model_name",
            "model_version_id",
            "metric_name",
            "created_at",
        ),
        Index(
            "ix_model_metrics_split",
            "model_version_id",
            "split_type",
            "epoch",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<ModelMetric(id={self.id}, model_version_id={self.model_version_id}, "
            f"metric_name={self.metric_name}, value={self.metric_value:.4f})>"
        )
