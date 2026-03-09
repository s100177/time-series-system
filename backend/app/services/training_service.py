from app.schemas.common import TaskRead
from app.schemas.prediction import TrainAcceptedData, TrainRequest
from app.services.dataset_service import DatasetService
from app.services.model_service import ModelService
from app.services.store import InMemoryStore


class TrainingService:
    def __init__(self) -> None:
        self.model_service = ModelService()
        self.dataset_service = DatasetService()

    async def submit_training(self, payload: TrainRequest) -> TrainAcceptedData:
        model = await self.model_service.get_model(payload.model_id)
        if model is None:
            raise ValueError(f"model {payload.model_id} does not exist")

        dataset = await self.dataset_service.get_dataset(payload.dataset_id)
        if dataset is None:
            raise ValueError(f"dataset {payload.dataset_id} does not exist")

        task = TaskRead(
            task_id=InMemoryStore.create_task_id("train"),
            status="queued",
            submitted_at=InMemoryStore.now(),
        )
        return TrainAcceptedData(
            task_id=task.task_id,
            status=task.status,
            model_id=model.id,
            dataset_id=dataset.id,
        )
