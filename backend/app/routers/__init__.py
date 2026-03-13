from fastapi import APIRouter

from app.routers.auth import router as auth_router
from app.routers.dataset_versions import router as dataset_versions_router
from app.routers.datasets import router as datasets_router
from app.routers.health import router as health_router
from app.routers.pipelines import router as pipelines_router
from app.routers.predictions import (
    prediction_jobs_router,
    predictions_router,
)
from app.routers.tasks import router as tasks_router
from app.routers.training import (
    model_versions_router,
    models_router,
    training_jobs_router,
)


api_router = APIRouter()
api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_router.include_router(health_router, tags=["health"])
api_router.include_router(models_router, prefix="/models", tags=["models"])
api_router.include_router(datasets_router, prefix="/datasets", tags=["datasets"])
api_router.include_router(dataset_versions_router, prefix="/dataset-versions", tags=["datasets"])
api_router.include_router(training_jobs_router, prefix="/training-jobs", tags=["training-jobs"])
api_router.include_router(model_versions_router, prefix="/model-versions", tags=["model-versions"])
api_router.include_router(pipelines_router, prefix="/preprocess-pipelines", tags=["preprocess-pipelines"])
api_router.include_router(predictions_router, prefix="/predictions", tags=["predictions"])
api_router.include_router(prediction_jobs_router, prefix="/prediction-jobs", tags=["prediction-jobs"])
api_router.include_router(tasks_router, prefix="/tasks", tags=["tasks"])

# Backward-compatible aliases during migration to v1 canonical resource names.
api_router.include_router(predictions_router, prefix="/predict", tags=["predict"], deprecated=True)
api_router.include_router(training_jobs_router, prefix="/train", tags=["train"], deprecated=True)
