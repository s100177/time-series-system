from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from app.pipeline import (
    APIPaginationConfig,
    CacheManager,
    CachePayload,
    DataLoader,
    DataPipelineService,
    DataSourceConfig,
    FeatureEngineeringConfig,
    InMemoryCacheBackend,
    PreprocessingConfig,
)


def test_csv_loader_supports_chunked_reads(tmp_path: Path) -> None:
    source_path = tmp_path / "series.csv"
    pd.DataFrame(
        {
            "timestamp": ["2026-01-01", "2026-01-02", "2026-01-03"],
            "value": [1.0, 2.0, 3.0],
        }
    ).to_csv(source_path, index=False)

    loader = DataLoader()
    chunks = list(
        loader.iter_load(
            DataSourceConfig(
                source_type="csv",
                path=source_path,
                chunk_size=2,
            )
        )
    )

    assert len(chunks) == 2
    assert chunks[0]["value"].tolist() == [1.0, 2.0]
    assert chunks[1]["value"].tolist() == [3.0]


def test_database_loader_reads_from_sqlite_table(tmp_path: Path) -> None:
    database_path = tmp_path / "pipeline.db"
    connection_uri = f"sqlite:///{database_path}"
    frame = pd.DataFrame(
        {
            "timestamp": ["2026-01-01", "2026-01-02"],
            "value": [10.0, 12.5],
        }
    )
    from sqlalchemy import create_engine

    engine = create_engine(connection_uri)
    try:
        frame.to_sql("series_data", con=engine, index=False, if_exists="replace")
    finally:
        engine.dispose()

    loader = DataLoader()
    loaded = loader.load(
        DataSourceConfig(
            source_type="database",
            connection_uri=connection_uri,
            table_name="series_data",
        )
    )

    assert loaded.shape == (2, 2)
    assert loaded["value"].tolist() == [10.0, 12.5]


def test_excel_loader_supports_chunk_slicing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    source_path = tmp_path / "series.xlsx"
    source_path.touch()

    def fake_read_excel(path: Path, sheet_name: str | int, dtype: dict[str, object] | None = None) -> pd.DataFrame:
        assert path == source_path
        assert sheet_name == 0
        return pd.DataFrame({"value": [1, 2, 3]})

    monkeypatch.setattr("app.pipeline.loaders.pd.read_excel", fake_read_excel)

    loader = DataLoader()
    chunks = list(
        loader.iter_load(
            DataSourceConfig(
                source_type="excel",
                path=source_path,
                chunk_size=2,
            )
        )
    )

    assert len(chunks) == 2
    assert chunks[0]["value"].tolist() == [1, 2]
    assert chunks[1]["value"].tolist() == [3]


def test_api_loader_supports_pagination(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def __init__(self, payload: dict[str, object]) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return self._payload

    def fake_request(*, method: str, url: str, headers: dict[str, str], params: dict[str, object], timeout: int):
        page = int(params["page"])
        if page == 1:
            return FakeResponse({"data": [{"value": 1}, {"value": 2}]})
        if page == 2:
            return FakeResponse({"data": [{"value": 3}]})
        return FakeResponse({"data": []})

    monkeypatch.setattr("app.pipeline.loaders.requests.request", fake_request)

    loader = DataLoader()
    loaded = loader.load(
        DataSourceConfig(
            source_type="api",
            url="https://example.test/series",
            pagination=APIPaginationConfig(page_size=2, max_pages=5),
        )
    )

    assert loaded["value"].tolist() == [1, 2, 3]


def test_preprocessing_handles_missing_outliers_and_normalization() -> None:
    service = DataPipelineService()
    source_frame = pd.DataFrame(
        {
            "timestamp": ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"],
            "value": [1.0, None, 1000.0, 4.0],
            "load": [10.0, 11.0, 12.0, 13.0],
        }
    )
    service.loader.load = lambda _: source_frame  # type: ignore[method-assign]

    result = service.process_dataset(
        source=DataSourceConfig(source_type="csv", path=Path("unused.csv")),
        preprocessing=PreprocessingConfig(
            missing_strategy="mean",
            outlier_strategy="zscore",
            outlier_threshold=1.0,
            normalization="minmax",
            feature_columns=["value", "load"],
            drop_outliers=False,
        ),
    )

    assert result.frame["value"].between(0.0, 1.0).all()
    assert result.frame["load"].between(0.0, 1.0).all()
    assert not result.frame.isna().any().any()


def test_feature_engineering_creates_time_statistical_and_lag_features() -> None:
    service = DataPipelineService()
    source_frame = pd.DataFrame(
        {
            "timestamp": ["2026-01-01", "2026-01-02", "2026-01-03"],
            "value": [10.0, 11.0, 12.0],
            "load": [100.0, 101.0, 102.0],
        }
    )
    service.loader.load = lambda _: source_frame  # type: ignore[method-assign]

    result = service.process_dataset(
        source=DataSourceConfig(source_type="csv", path=Path("unused.csv")),
        preprocessing=PreprocessingConfig(
            missing_strategy="mean",
            normalization="none",
            outlier_strategy="none",
        ),
        features=FeatureEngineeringConfig(
            time_column="timestamp",
            lag_features={"value": [1]},
            rolling_windows={"value": [2]},
            statistics_columns=["value", "load"],
        ),
    )

    assert "month" in result.frame.columns
    assert "value_lag_1" in result.frame.columns
    assert "value_rolling_mean_2" in result.frame.columns
    assert "stat_row_mean" in result.frame.columns


def test_pipeline_caches_processed_results() -> None:
    cache_manager = CacheManager(backend=InMemoryCacheBackend())
    service = DataPipelineService(cache_manager=cache_manager)
    source_frame = pd.DataFrame(
        {
            "timestamp": ["2026-01-01", "2026-01-02"],
            "value": [1.0, 2.0],
        }
    )
    service.loader.load = lambda _: source_frame  # type: ignore[method-assign]

    result = service.process_dataset(
        source=DataSourceConfig(source_type="csv", path=Path("unused.csv")),
        preprocessing=PreprocessingConfig(normalization="standard", outlier_strategy="none"),
        cache=CachePayload(key="dataset:processed", ttl_seconds=60),
    )

    cached = cache_manager.get_dataframe("dataset:processed")
    assert result.cache_key == "dataset:processed"
    assert cached is not None
    assert cached.shape == (2, 2)


def test_pipeline_supports_chunk_processing(tmp_path: Path) -> None:
    source_path = tmp_path / "large.csv"
    pd.DataFrame(
        {
            "timestamp": ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"],
            "value": [1.0, 2.0, 3.0, 4.0],
        }
    ).to_csv(source_path, index=False)

    cache_manager = CacheManager(backend=InMemoryCacheBackend())
    service = DataPipelineService(cache_manager=cache_manager)
    results = list(
        service.process_dataset_in_chunks(
            source=DataSourceConfig(source_type="csv", path=source_path, chunk_size=2),
            preprocessing=PreprocessingConfig(normalization="standard", outlier_strategy="none"),
            features=FeatureEngineeringConfig(time_column="timestamp"),
            cache=CachePayload(key="dataset:chunks", ttl_seconds=60),
        )
    )

    assert len(results) == 2
    assert results[0].metadata["chunk_index"] == 1
    assert results[1].metadata["chunk_index"] == 2
    assert results[0].cache_key is not None
    assert cache_manager.get_dataframe(results[0].cache_key or "") is not None
