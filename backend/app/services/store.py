import asyncio
from datetime import UTC, datetime
from uuid import uuid4

from app.schemas.dataset import DatasetRead
from app.schemas.model import ModelRead


class InMemoryStore:
    _lock: asyncio.Lock = asyncio.Lock()
    _dataset_seq: int = 1
    _model_seq: int = 1
    _datasets: list[DatasetRead] = []
    _models: list[ModelRead] = []

    @classmethod
    async def reset(cls) -> None:
        async with cls._lock:
            cls._dataset_seq = 1
            cls._model_seq = 1
            cls._datasets = []
            cls._models = []

    @classmethod
    async def list_datasets(cls) -> list[DatasetRead]:
        async with cls._lock:
            return list(cls._datasets)

    @classmethod
    async def add_dataset(cls, dataset: DatasetRead) -> DatasetRead:
        async with cls._lock:
            persisted = dataset.model_copy(update={"id": cls._dataset_seq})
            cls._dataset_seq += 1
            cls._datasets.append(persisted)
            return persisted

    @classmethod
    async def get_dataset(cls, dataset_id: int) -> DatasetRead | None:
        async with cls._lock:
            return next((item for item in cls._datasets if item.id == dataset_id), None)

    @classmethod
    async def list_models(cls) -> list[ModelRead]:
        async with cls._lock:
            return list(cls._models)

    @classmethod
    async def add_model(cls, model: ModelRead) -> ModelRead:
        async with cls._lock:
            persisted = model.model_copy(update={"id": cls._model_seq})
            cls._model_seq += 1
            cls._models.append(persisted)
            return persisted

    @classmethod
    async def get_model(cls, model_id: int) -> ModelRead | None:
        async with cls._lock:
            return next((item for item in cls._models if item.id == model_id), None)

    @staticmethod
    def create_task_id(prefix: str) -> str:
        return f"{prefix}_{uuid4().hex}"

    @staticmethod
    def now() -> datetime:
        return datetime.now(UTC)
