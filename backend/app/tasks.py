from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.celery_app import celery_app
from app.config import get_settings
from app.pipeline import (
    APIPaginationConfig,
    CacheManager,
    CachePayload,
    DataPipelineService,
    DataSourceConfig,
    FeatureEngineeringConfig,
    PreprocessingConfig,
)


settings = get_settings()


def _build_pipeline_service() -> DataPipelineService:
    cache_manager = CacheManager(redis_url=settings.redis_url)
    return DataPipelineService(cache_manager=cache_manager)


def _parse_source_config(payload: dict[str, Any]) -> DataSourceConfig:
    pagination_payload = payload.get("pagination")
    pagination = APIPaginationConfig(**pagination_payload) if pagination_payload else None
    path_value = payload.get("path")
    return DataSourceConfig(
        source_type=payload["source_type"],
        path=Path(path_value) if path_value else None,
        url=payload.get("url"),
        connection_uri=payload.get("connection_uri"),
        query=payload.get("query"),
        table_name=payload.get("table_name"),
        request_method=payload.get("request_method", "GET"),
        headers=payload.get("headers", {}),
        params=payload.get("params", {}),
        request_timeout=payload.get("request_timeout", 30),
        sheet_name=payload.get("sheet_name", 0),
        chunk_size=payload.get("chunk_size"),
        pagination=pagination,
        json_normalize_record_path=payload.get("json_normalize_record_path"),
        dtype=payload.get("dtype"),
    )


@celery_app.task(name="app.tasks.ping")
def ping() -> dict[str, str]:
    return {
        "status": "ok",
        "timestamp": datetime.now(UTC).isoformat(),
    }


@celery_app.task(name="app.tasks.preprocess_dataset")
def preprocess_dataset(
    source_config: dict[str, Any],
    preprocessing_config: dict[str, Any],
    feature_config: dict[str, Any] | None = None,
    cache_key: str | None = None,
    cache_ttl_seconds: int | None = None,
) -> dict[str, Any]:
    service = _build_pipeline_service()
    source = _parse_source_config(source_config)
    preprocessing = PreprocessingConfig(**preprocessing_config)
    features = FeatureEngineeringConfig(**feature_config) if feature_config else None
    cache = None
    if cache_key:
        cache = CachePayload(
            key=cache_key,
            ttl_seconds=cache_ttl_seconds or settings.cache_default_ttl_seconds,
        )

    result = service.process_dataset(
        source=source,
        preprocessing=preprocessing,
        features=features,
        cache=cache,
    )
    return {
        "status": "ok",
        "timestamp": datetime.now(UTC).isoformat(),
        "cache_key": result.cache_key,
        "metadata": result.metadata,
    }
