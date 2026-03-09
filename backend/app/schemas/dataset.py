from datetime import datetime

from pydantic import BaseModel, Field


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    time_column: str = Field(min_length=1, max_length=128)
    target_columns: list[str] = Field(default_factory=list)
    frequency: str = Field(min_length=1, max_length=32)


class DatasetRead(BaseModel):
    id: int
    name: str
    description: str | None = None
    status: str
    created_at: datetime
