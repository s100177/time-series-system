from __future__ import annotations

from dataclasses import dataclass

from app.tasks import ping, preprocess_dataset


def test_ping_task_executes_eagerly() -> None:
    result = ping.delay().get()

    assert result["status"] == "ok"
    assert "timestamp" in result


def test_preprocess_dataset_task_executes_eagerly(monkeypatch) -> None:
    @dataclass
    class FakeResult:
        cache_key: str
        metadata: dict[str, object]

    class FakeService:
        def process_dataset(self, **kwargs):
            assert kwargs["source"].source_type == "csv"
            assert kwargs["preprocessing"].missing_strategy == "mean"
            assert kwargs["features"] is None
            return FakeResult(
                cache_key="cache:dataset:1",
                metadata={"rows": 2, "columns": ["timestamp", "value"]},
            )

    monkeypatch.setattr("app.tasks._build_pipeline_service", lambda: FakeService())

    async_result = preprocess_dataset.delay(
        source_config={"source_type": "csv", "path": "/tmp/series.csv"},
        preprocessing_config={
            "missing_strategy": "mean",
            "outlier_strategy": "none",
            "normalization": "none",
        },
    )

    payload = async_result.get()
    assert payload["status"] == "ok"
    assert payload["cache_key"] == "cache:dataset:1"
    assert payload["metadata"]["rows"] == 2
