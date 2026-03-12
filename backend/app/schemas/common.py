from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field


T = TypeVar("T")


class AppResponse(BaseModel, Generic[T]):
    code: int = 0
    message: str = "success"
    data: T | None = None
    request_id: str = Field(min_length=1)

    model_config = ConfigDict(populate_by_name=True)


class ErrorResponse(BaseModel):
    code: int = Field(json_schema_extra={"ge": 1})
    message: str = Field(min_length=1)
    data: None = None
    request_id: str = Field(min_length=1)
    details: dict[str, object] | None = None


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    total: int = Field(default=0, ge=0)
    request_id: str = Field(default="", description="Echoed request id for tracing")


class TaskRead(BaseModel):
    task_id: str = Field(min_length=1)
    status: str = Field(min_length=1)
    submitted_at: datetime
