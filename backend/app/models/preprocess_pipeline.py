from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.base import Base


class PreprocessPipeline(Base):
    __tablename__ = "preprocess_pipelines"
    __table_args__ = (
        CheckConstraint(
            "missing_value_strategy IN ('drop', 'mean', 'median', 'mode', 'forward_fill', 'backward_fill', 'constant')",
            name="chk_missing_strategy",
        ),
        CheckConstraint(
            "scaling_strategy IN ('none', 'standard', 'minmax', 'robust')",
            name="chk_scaling_strategy",
        ),
        CheckConstraint(
            "outlier_strategy IN ('none', 'zscore', 'iqr')",
            name="chk_outlier_strategy",
        ),
        Index("ix_pipelines_owner_active", "owner_id", "is_active"),
        Index("ix_pipelines_usage", "usage_count", unique=False),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    # 管道配置
    missing_value_strategy: Mapped[str] = mapped_column(String(32), nullable=False)
    scaling_strategy: Mapped[str] = mapped_column(String(32), nullable=False, default="standard")
    outlier_strategy: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    outlier_threshold: Mapped[float] = mapped_column(Numeric, nullable=False, default=3.0)
    drop_outliers: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fill_value: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    window_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    horizon: Mapped[int | None] = mapped_column(Integer, nullable=True)
    feature_columns: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)

    # 使用统计
    usage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # 生命周期
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # 关系
    owner: Mapped["User"] = relationship(back_populates="preprocess_pipelines")
