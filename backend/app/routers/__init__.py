from fastapi import APIRouter

from app.routers.datasets import router as datasets_router
from app.routers.health import router as health_router
from app.routers.models import router as models_router
from app.routers.predictions import router as predictions_router


api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(datasets_router, prefix="/datasets", tags=["datasets"])
api_router.include_router(models_router, prefix="/models", tags=["models"])
api_router.include_router(predictions_router, prefix="/predictions", tags=["predictions"])
