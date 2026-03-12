from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.error_handlers import BusinessException
from app.models.dataset import Dataset
from app.models.dataset_version import DatasetVersion
from app.schemas.dataset import DatasetUploadMetadata
from app.services.dataset_service import AuditContext, DatasetService


class FakeUploadFile:
    def __init__(self, name: str, content: bytes, content_type: str = "text/csv"):
        self.filename = name
        self.content_type = content_type
        self._stream = BytesIO(content)

    async def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)

    async def seek(self, offset: int) -> None:
        self._stream.seek(offset)


class FakeScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value

    def scalar_one(self):
        return self._value

    def scalars(self):
        return SimpleNamespace(all=lambda: list(self._value))


class FakeSession:
    def __init__(self, dataset=None):
        self.dataset = dataset
        self.added: list[object] = []
        self._next_id = 1
        self.commit = AsyncMock()
        self.refresh = AsyncMock()
        self._execute_queue: list[FakeScalarResult] = []

    def add(self, obj) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                obj.id = self._next_id
                self._next_id += 1

    async def execute(self, stmt):
        if self._execute_queue:
            return self._execute_queue.pop(0)
        return FakeScalarResult(self.dataset)

    async def get(self, model, key):
        return None


@pytest.mark.anyio
async def test_dataset_service_create_dataset_with_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = DatasetService()
    session = FakeSession()
    monkeypatch.setattr("app.services.dataset_service.settings.raw_data_root", tmp_path)

    version = await service.create_dataset_with_file(
        session,
        file=FakeUploadFile("demo.csv", b"ts,value\n2026-01-01,1.0\n"),
        metadata=DatasetUploadMetadata(
            name="demo",
            description="demo dataset",
            time_column="ts",
            target_columns=["value"],
            frequency="1h",
        ),
        audit=AuditContext("req-ds", 1, "127.0.0.1", "pytest"),
    )

    assert version.id is not None
    assert version.raw_file_uri is not None
    assert Path(version.raw_file_uri).exists()
    dataset = next(item for item in session.added if isinstance(item, Dataset))
    assert dataset.current_version_id == version.id


@pytest.mark.anyio
async def test_dataset_service_get_preview_reads_rows(tmp_path: Path) -> None:
    service = DatasetService()
    csv_path = tmp_path / "preview.csv"
    csv_path.write_text("ts,value\n2026-01-01,1.0\n2026-01-02,2.0\n", encoding="utf-8")
    version = DatasetVersion(
        id=10,
        dataset_id=1,
        version_no=1,
        source_type="upload",
        raw_file_uri=str(csv_path),
        processed_file_uri=None,
        time_column="ts",
        target_columns=["value"],
        feature_columns=[],
        frequency="1h",
        row_count=2,
        status="ready",
        schema_snapshot={},
        preprocess_snapshot={},
        created_by=1,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    dataset = Dataset(
        id=1,
        name="demo",
        description="demo",
        owner_id=1,
        status="active",
        current_version_id=10,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    dataset.current_version = version
    dataset.versions = [version]
    session = FakeSession(dataset=dataset)

    preview = await service.get_preview(session, 1, rows=1)

    assert preview.preview_count == 1
    assert preview.row_count == 2
    assert preview.rows[0]["value"] == 1.0


@pytest.mark.anyio
async def test_dataset_service_rejects_bad_extension() -> None:
    service = DatasetService()
    session = FakeSession()

    with pytest.raises(BusinessException):
        await service.create_dataset_with_file(
            session,
            file=FakeUploadFile("demo.txt", b"bad"),
            metadata=DatasetUploadMetadata(
                name="bad",
                description=None,
                time_column="ts",
                target_columns=["value"],
                frequency="1h",
            ),
        )


@pytest.mark.anyio
async def test_dataset_service_list_get_quality_and_preprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    service = DatasetService()
    now = datetime.now(UTC)
    version = DatasetVersion(
        id=10,
        dataset_id=1,
        version_no=2,
        source_type="upload",
        raw_file_uri="/tmp/raw.csv",
        processed_file_uri="/tmp/processed.csv",
        time_column="ts",
        target_columns=["value"],
        feature_columns=["temp"],
        frequency="1h",
        row_count=2,
        status="uploaded",
        schema_snapshot={},
        preprocess_snapshot={},
        created_by=1,
        created_at=now,
        updated_at=now,
    )
    dataset = Dataset(
        id=1,
        name="demo",
        description="demo",
        owner_id=1,
        status="active",
        current_version_id=10,
        created_at=now,
        updated_at=now,
    )
    older = DatasetVersion(
        id=9,
        dataset_id=1,
        version_no=1,
        source_type="upload",
        raw_file_uri="/tmp/old.csv",
        processed_file_uri=None,
        time_column="ts",
        target_columns=["value"],
        feature_columns=[],
        frequency="1h",
        row_count=1,
        status="ready",
        schema_snapshot={},
        preprocess_snapshot={},
        created_by=1,
        created_at=now,
        updated_at=now,
    )
    dataset.versions = [older, version]
    session = FakeSession(dataset=dataset)
    session.get = AsyncMock(side_effect=lambda model, key: version if key == 10 else None)
    session._execute_queue = [
        FakeScalarResult(1),
        FakeScalarResult([dataset]),
        FakeScalarResult(dataset),
        FakeScalarResult(None),  # DataQualityReport query returns None (fallback to PreprocessJob)
        FakeScalarResult(SimpleNamespace(output_summary={"rows": 2}, finished_at=now)),
    ]

    monkeypatch.setattr(
        "app.tasks.preprocess_dataset",
        SimpleNamespace(apply_async=lambda **kwargs: SimpleNamespace(id="celery-preprocess")),
    )

    listed = await service.list_datasets(session, page=1, page_size=20, keyword="de", status="active")
    detailed = await service.get_dataset(session, 1)
    preprocess = await service.trigger_preprocess(
        session,
        version_id=10,
        config=SimpleNamespace(model_dump=lambda: {"missing_value_strategy": "mean"}),
        audit=AuditContext("req-ds", 1, "127.0.0.1", "pytest"),
    )
    report = await service.get_quality_report(session, version_id=10)

    assert listed.total == 1
    assert detailed is not None
    assert detailed.versions[0].version_no == 2
    assert preprocess.status == "queued"
    assert report.report["rows"] == 2


@pytest.mark.anyio
async def test_dataset_service_read_frame_and_save_upload_limit(tmp_path: Path) -> None:
    service = DatasetService()
    csv_path = tmp_path / "ok.csv"
    csv_path.write_text("ts,value\n2026-01-01,1.0\n", encoding="utf-8")

    frame = service._read_frame(csv_path)
    assert list(frame.columns) == ["ts", "value"]

    with pytest.raises(BusinessException):
        service._read_frame(tmp_path / "bad.txt")

    big_file = FakeUploadFile("big.csv", b"x" * (1024 * 1024 + 1))
    from app.services import dataset_service as dataset_service_module

    original_limit = dataset_service_module.MAX_UPLOAD_BYTES
    dataset_service_module.MAX_UPLOAD_BYTES = 1024 * 1024
    try:
        with pytest.raises(BusinessException):
            await service._save_upload_file(big_file, tmp_path / "too-big.csv")
    finally:
        dataset_service_module.MAX_UPLOAD_BYTES = original_limit
