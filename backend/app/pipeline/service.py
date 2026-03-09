from __future__ import annotations

from collections.abc import Iterator
from hashlib import sha256

from app.pipeline.cache import CacheManager
from app.pipeline.features import FeatureEngineer
from app.pipeline.loaders import DataLoader
from app.pipeline.preprocessing import DataPreprocessor
from app.pipeline.types import (
    CachePayload,
    DataSourceConfig,
    FeatureEngineeringConfig,
    PipelineResult,
    PreprocessingConfig,
)


class DataPipelineService:
    def __init__(
        self,
        loader: DataLoader | None = None,
        preprocessor: DataPreprocessor | None = None,
        feature_engineer: FeatureEngineer | None = None,
        cache_manager: CacheManager | None = None,
    ) -> None:
        self.loader = loader or DataLoader()
        self.preprocessor = preprocessor or DataPreprocessor()
        self.feature_engineer = feature_engineer or FeatureEngineer()
        self.cache_manager = cache_manager

    def process_dataset(
        self,
        source: DataSourceConfig,
        preprocessing: PreprocessingConfig,
        features: FeatureEngineeringConfig | None = None,
        cache: CachePayload | None = None,
    ) -> PipelineResult:
        frame = self.loader.load(source)
        processed, _ = self.preprocessor.fit_transform(frame, preprocessing)
        if features is not None:
            processed = self.feature_engineer.transform(processed, features)

        cache_key = None
        if cache and self.cache_manager is not None:
            cache_key = cache.key
            self.cache_manager.set_dataframe(cache.key, processed, ttl_seconds=cache.ttl_seconds)

        return PipelineResult(
            frame=processed,
            cache_key=cache_key,
            metadata={
                "rows": int(len(processed)),
                "columns": processed.columns.tolist(),
            },
        )

    def process_dataset_in_chunks(
        self,
        source: DataSourceConfig,
        preprocessing: PreprocessingConfig,
        features: FeatureEngineeringConfig | None = None,
        cache: CachePayload | None = None,
    ) -> Iterator[PipelineResult]:
        for index, chunk in enumerate(self.loader.iter_load(source), start=1):
            processed, _ = self.preprocessor.fit_transform(chunk, preprocessing)
            if features is not None:
                processed = self.feature_engineer.transform(processed, features)

            cache_key = None
            if cache and self.cache_manager is not None:
                cache_key = self._chunk_cache_key(cache.key, index)
                self.cache_manager.set_dataframe(cache_key, processed, ttl_seconds=cache.ttl_seconds)

            yield PipelineResult(
                frame=processed,
                cache_key=cache_key,
                metadata={
                    "chunk_index": index,
                    "rows": int(len(processed)),
                    "columns": processed.columns.tolist(),
                },
            )

    @staticmethod
    def _chunk_cache_key(base_key: str, chunk_index: int) -> str:
        digest = sha256(f"{base_key}:{chunk_index}".encode("utf-8")).hexdigest()[:12]
        return f"{base_key}:chunk:{chunk_index}:{digest}"
