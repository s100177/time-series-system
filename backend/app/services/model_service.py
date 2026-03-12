from app.schemas.model import ModelCatalogItem, ModelCreate, ModelRead
from app.services.store import InMemoryStore


class ModelService:
    async def list_supported_models(self) -> list[ModelCatalogItem]:
        return [
            ModelCatalogItem(
                model_type="informer",
                name="Informer",
                description="Long-sequence time-series forecasting baseline.",
                default_train_config={
                    "seq_len": 96,
                    "label_len": 48,
                    "pred_len": 24,
                    "batch_size": 32,
                    "epochs": 20,
                    "learning_rate": 0.0001,
                },
            ),
            ModelCatalogItem(
                model_type="autoformer",
                name="Autoformer",
                description="Decomposition-based forecasting model.",
                default_train_config={
                    "seq_len": 96,
                    "label_len": 48,
                    "pred_len": 24,
                    "batch_size": 32,
                    "epochs": 20,
                    "learning_rate": 0.0001,
                },
            ),
            ModelCatalogItem(
                model_type="transformer",
                name="Transformer",
                description="Vanilla Transformer baseline for forecasting.",
                default_train_config={
                    "seq_len": 96,
                    "label_len": 48,
                    "pred_len": 24,
                    "batch_size": 32,
                    "epochs": 20,
                    "learning_rate": 0.0001,
                },
            ),
        ]

    async def list_models(self) -> list[ModelRead]:
        return await InMemoryStore.list_models()

    async def create_model(self, payload: ModelCreate) -> ModelRead:
        supported = {item.model_type for item in await self.list_supported_models()}
        if payload.model_type not in supported:
            raise ValueError(f"unsupported model_type: {payload.model_type}")

        model = ModelRead(
            id=0,
            model_name=payload.model_name,
            model_type=payload.model_type,
            version_no=payload.version_no,
            status="registered",
            train_config=payload.train_config,
            created_at=InMemoryStore.now(),
        )
        return await InMemoryStore.add_model(model)

    async def get_model(self, model_id: int) -> ModelRead | None:
        return await InMemoryStore.get_model(model_id)
