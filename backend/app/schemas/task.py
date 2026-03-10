from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class TaskListItem(BaseModel):
    task_id: int
    task_type: str
    business_type: str
    business_id: int | None = None
    status: str
    progress: float = 0.0
    queue_name: str | None = None
    retry_count: int = 0
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class TaskDetail(TaskListItem):
    celery_task_id: str | None = None
    worker_name: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    input_snapshot: dict[str, Any] | None = None
    result_snapshot: dict[str, Any] | None = None


class TaskLogItem(BaseModel):
    id: int
    task_run_id: int
    level: str
    message: str
    details: dict[str, Any] | None = None
    created_at: datetime


class TaskActionResponse(BaseModel):
    task_id: int
    status: str
    message: str | None = None
