from app.schemas.model import ModelCatalogItem


class ModelService:
    async def list_supported_models(self) -> list[ModelCatalogItem]:
        return [
            ModelCatalogItem(
                key="informer",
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
                key="autoformer",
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
        ]
