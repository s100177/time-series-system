from datetime import datetime

from pydantic import BaseModel, Field


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    time_column: str = Field(min_length=1, max_length=128)
    target_columns: list[str] = Field(min_length=1)
    frequency: str = Field(min_length=1, max_length=32)


class DatasetRead(BaseModel):
    id: int
    name: str
    description: str | None = None
    time_column: str
    target_columns: list[str]
    frequency: str
    status: str
    created_at: datetime
