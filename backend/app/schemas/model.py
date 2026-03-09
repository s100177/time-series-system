from pydantic import BaseModel, Field


class ModelCatalogItem(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    description: str
    default_train_config: dict[str, int | float | str]
