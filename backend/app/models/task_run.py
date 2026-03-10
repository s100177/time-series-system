from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.base import Base


class TaskRun(Base):
    __tablename__ = "task_runs"
    __table_args__ = (
        UniqueConstraint("celery_task_id", name="uq_task_runs_celery_task_id"),
        Index("ix_task_runs_type_status_created_at", "task_type", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    business_type: Mapped[str] = mapped_column(String(64), nullable=False)
    business_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    queue_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="created", nullable=False)
    progress: Mapped[float] = mapped_column(nullable=False, default=0.0)
    input_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    result_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    worker_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    requester: Mapped["User | None"] = relationship(back_populates="task_runs_requested")
    preprocess_job: Mapped["PreprocessJob | None"] = relationship(back_populates="task_run", uselist=False)
    training_job: Mapped["TrainingJob | None"] = relationship(back_populates="task_run", uselist=False)
    prediction_job: Mapped["PredictionJob | None"] = relationship(back_populates="task_run", uselist=False)
    logs: Mapped[list["TaskLog"]] = relationship(back_populates="task_run", cascade="all, delete-orphan")
