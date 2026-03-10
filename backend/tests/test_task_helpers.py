from __future__ import annotations

import asyncio
import csv
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

from app.models.dataset_version import DatasetVersion
from app.tasks import (
    _append_task_log,
    _build_quality_report,
    _parse_source_config,
    _read_prediction_input,
    _safe_float,
    _source_from_dataset_version,
    _to_input_chunks,
    _to_pipeline_preprocessing_config,
    _write_prediction_csv,
)


class FakeSession:
    def __init__(self) -> None:
        self.added: list[object] = []

    def add(self, obj) -> None:
        self.added.append(obj)


def test_parse_source_config_builds_typed_payload() -> None:
    config = _parse_source_config(
        {
            "source_type": "api",
            "url": "https://example.test/data",
            "request_method": "POST",
            "headers": {"X-Test": "1"},
            "params": {"page": 1},
            "pagination": {"page_size": 20, "max_pages": 2},
        }
    )

    assert config.source_type == "api"
    assert config.request_method == "POST"
    assert config.pagination is not None
    assert config.pagination.page_size == 20


def test_to_pipeline_preprocessing_config_supports_new_and_legacy_fields() -> None:
    modern = _to_pipeline_preprocessing_config(
        {"missing_value_strategy": "mean", "scaling_strategy": "minmax", "drop_outliers": True}
    )
    legacy = _to_pipeline_preprocessing_config({"missing_strategy": "median", "normalization": "robust"})

    assert modern.missing_strategy == "mean"
    assert modern.normalization == "minmax"
    assert modern.drop_outliers is True
    assert legacy.missing_strategy == "median"
    assert legacy.normalization == "robust"


def test_source_from_dataset_version_and_safe_float() -> None:
    version = DatasetVersion(
        id=1,
        dataset_id=2,
        version_no=3,
        source_type="csv",
        raw_file_uri="/tmp/series.csv",
        processed_file_uri=None,
        time_column="ts",
        target_columns=["value"],
        feature_columns=[],
        frequency="1h",
        row_count=3,
        status="ready",
        schema_snapshot={},
        preprocess_snapshot={},
        created_by=1,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    source = _source_from_dataset_version(version)

    assert source.source_type == "csv"
    assert _safe_float("2.5") == 2.5
    assert _safe_float(float("nan")) is None


def test_quality_report_and_input_chunking(tmp_path: Path) -> None:
    raw = pd.DataFrame(
        {
            "ts": ["2026-01-01", "2026-01-02", "2026-01-03"],
            "value": [1.0, None, 100.0],
        }
    )
    processed = pd.DataFrame({"ts": ["2026-01-01", "2026-01-02"], "value": [0.1, 0.2]})

    report = _build_quality_report(raw, processed)
    assert report["row_count_raw"] == 3
    assert report["row_count_processed"] == 2
    assert report["missing"]["total_missing"] == 1

    csv_path = tmp_path / "pred.csv"
    raw.to_csv(csv_path, index=False)
    frame = _read_prediction_input(csv_path)
    chunks = _to_input_chunks(frame, time_column="ts", value_columns=["value"], chunk_size=2)

    assert len(chunks) == 2
    assert chunks[0][0]["values"]["value"] == 1.0


def test_write_prediction_csv_and_append_task_log(tmp_path: Path) -> None:
    output = tmp_path / "prediction" / "result.csv"
    _write_prediction_csv(
        output,
        [
            {"ts": "2026-03-10T00:00:00Z", "series_key": "chunk_0", "predicted_value": 12.5},
        ],
    )

    with output.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["predicted_value"] == "12.5"

    session = FakeSession()
    asyncio.run(_append_task_log(session, task_run_id=1, level="info", message="started", details={"a": 1}))
    assert len(session.added) == 1
