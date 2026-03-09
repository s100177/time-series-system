from app.schemas.common import TaskRead
from app.schemas.prediction import PredictAcceptedData, PredictRequest
from app.services.model_service import ModelService
from app.services.store import InMemoryStore


class PredictionService:
    def __init__(self) -> None:
        self.model_service = ModelService()

    async def submit_prediction(self, payload: PredictRequest) -> PredictAcceptedData:
        model = await self.model_service.get_model(payload.model_id)
        if model is None:
            raise ValueError(f"model {payload.model_id} does not exist")

        task = TaskRead(
            task_id=InMemoryStore.create_task_id("predict"),
            status="queued",
            submitted_at=InMemoryStore.now(),
        )
        return PredictAcceptedData(
            task_id=task.task_id,
            status=task.status,
            model_id=model.id,
        )
