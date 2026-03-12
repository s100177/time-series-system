from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.error_handlers import register_exception_handlers
from app.routers import api_router


settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    for path in (
        settings.storage_root,
        settings.raw_data_root,
        settings.processed_data_root,
        settings.model_root,
        settings.prediction_root,
        settings.log_root,
    ):
        path.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
    description="REST API for time-series datasets, model management, training, and prediction.",
    swagger_ui_parameters={"persistAuthorization": True},
    docs_url=f"{settings.api_v1_prefix}/docs",
    redoc_url=f"{settings.api_v1_prefix}/redoc",
    openapi_url=f"{settings.api_v1_prefix}/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*", "X-Request-Id", "X-Idempotency-Key"],
    expose_headers=["X-Request-Id"],
)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next) -> Response:
    request_id = request.headers.get("X-Request-Id", f"req_{uuid4().hex}")
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-Id"] = request_id
    return response


register_exception_handlers(app)
app.include_router(api_router, prefix=settings.api_v1_prefix)
