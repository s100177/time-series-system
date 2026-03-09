from fastapi import APIRouter

from app.routers.auth import router as auth_router
from app.routers.datasets import router as datasets_router
from app.routers.health import router as health_router
from app.routers.models import router as models_router
from app.routers.predictions import router as predictions_router
from app.routers.training import router as training_router


api_router = APIRouter()
api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_router.include_router(health_router, tags=["health"])
api_router.include_router(predictions_router, prefix="/predict", tags=["predict"])
api_router.include_router(training_router, prefix="/train", tags=["train"])
api_router.include_router(models_router, prefix="/models", tags=["models"])
api_router.include_router(datasets_router, prefix="/datasets", tags=["datasets"])
