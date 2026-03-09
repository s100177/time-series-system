from datetime import datetime

from pydantic import BaseModel, Field


class ModelCatalogItem(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    description: str
    default_train_config: dict[str, int | float | str]


class ModelCreate(BaseModel):
    model_name: str = Field(min_length=1, max_length=255)
    model_type: str = Field(min_length=1, max_length=64)
    version_no: str = Field(min_length=1, max_length=32)
    train_config: dict[str, int | float | str] = Field(default_factory=dict)


class ModelRead(BaseModel):
    id: int
    model_name: str
    model_type: str
    version_no: str
    status: str
    train_config: dict[str, int | float | str]
    created_at: datetime
