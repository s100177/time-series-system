from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

from app.algorithm import adapter


def test_algorithm_adapter_merges_runtime_config(monkeypatch) -> None:
    captured = {}

    class FakeTSLibAdapter:
        @staticmethod
        def train(*, model_type, dataset_ref, train_config, output_dir):
            captured["model_type"] = model_type
            captured["dataset_ref"] = dataset_ref
            captured["train_config"] = train_config
            captured["output_dir"] = output_dir
            return SimpleNamespace(
                model_file_uri="/tmp/model.pt",
                config_snapshot_uri="/tmp/config.json",
                log_uri="/tmp/train.log",
                metrics={"mae": 0.1},
            )

    fake_pkg = ModuleType("algorithm")
    fake_pkg.__path__ = []  # type: ignore[attr-defined]
    fake_submodule = ModuleType("algorithm.tslib_adapter")
    fake_submodule.TSLibAdapter = FakeTSLibAdapter
    monkeypatch.setitem(sys.modules, "algorithm", fake_pkg)
    monkeypatch.setitem(sys.modules, "algorithm.tslib_adapter", fake_submodule)

    result = adapter.train(
        model_type="informer",
        dataset_ref={"dataset_version_id": 1},
        train_config={"epochs": 5},
        runtime_config={"device": "cpu", "epochs": 9},
        output_dir=Path("/tmp/out"),
    )

    assert captured["train_config"]["epochs"] == 5
    assert captured["train_config"]["device"] == "cpu"
    assert result["model_file_uri"] == "/tmp/model.pt"
