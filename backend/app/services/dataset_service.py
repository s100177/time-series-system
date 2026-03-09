from datetime import UTC, datetime

from app.schemas.common import PaginatedResponse
from app.schemas.dataset import DatasetCreate, DatasetRead


class DatasetService:
    async def list_datasets(self, page: int = 1, page_size: int = 20) -> PaginatedResponse[DatasetRead]:
        now = datetime.now(UTC)
        items = [
            DatasetRead(
                id=1,
                name="demo-power-load",
                description="Bootstrap dataset placeholder",
                status="ready",
                created_at=now,
            )
        ]
        return PaginatedResponse[DatasetRead](items=items, page=page, page_size=page_size, total=len(items))

    async def create_dataset(self, payload: DatasetCreate) -> DatasetRead:
        return DatasetRead(
            id=1,
            name=payload.name,
            description=payload.description,
            status="uploaded",
            created_at=datetime.now(UTC),
        )
