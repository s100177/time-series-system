from app.schemas.common import PaginatedResponse
from app.schemas.dataset import DatasetCreate, DatasetRead
from app.services.store import InMemoryStore


class DatasetService:
    async def list_datasets(self, page: int = 1, page_size: int = 20) -> PaginatedResponse[DatasetRead]:
        items = await InMemoryStore.list_datasets()
        start = (page - 1) * page_size
        end = start + page_size
        return PaginatedResponse[DatasetRead](
            items=items[start:end],
            page=page,
            page_size=page_size,
            total=len(items),
        )

    async def create_dataset(self, payload: DatasetCreate) -> DatasetRead:
        dataset = DatasetRead(
            id=0,
            name=payload.name,
            description=payload.description,
            time_column=payload.time_column,
            target_columns=payload.target_columns,
            frequency=payload.frequency,
            status="uploaded",
            created_at=InMemoryStore.now(),
        )
        return await InMemoryStore.add_dataset(dataset)

    async def get_dataset(self, dataset_id: int) -> DatasetRead | None:
        return await InMemoryStore.get_dataset(dataset_id)
