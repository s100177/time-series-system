from __future__ import annotations

import asyncio
import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.algorithm.adapter import train as train_with_adapter
from app.celery_app import celery_app
from app.config import get_settings
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import make_task_session
from app.models.dataset_version import DatasetVersion
from app.models.model_version import ModelVersion
from app.models.prediction_job import PredictionJob
from app.models.preprocess_job import PreprocessJob
from app.models.task_log import TaskLog
from app.models.task_run import TaskRun
from app.models.time_series import PredictionPoint
from app.models.training_job import TrainingJob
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


def _get_tslib_adapter():
    from algorithm.tslib_adapter import TSLibAdapter

    return TSLibAdapter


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


def _to_pipeline_preprocessing_config(config: dict[str, Any]) -> PreprocessingConfig:
    if "missing_value_strategy" in config:
        missing_strategy = config.get("missing_value_strategy", "forward_fill")
        normalization = config.get("scaling_strategy", "standard")
    else:
        missing_strategy = config.get("missing_strategy", "forward_fill")
        normalization = config.get("normalization", "standard")
    return PreprocessingConfig(
        missing_strategy=missing_strategy,
        fill_value=config.get("fill_value"),
        outlier_strategy=config.get("outlier_strategy", "none"),
        outlier_threshold=float(config.get("outlier_threshold", 3.0)),
        normalization=normalization,
        feature_columns=config.get("feature_columns") or None,
        drop_outliers=bool(config.get("drop_outliers", False)),
    )


def _source_from_dataset_version(version: DatasetVersion) -> DataSourceConfig:
    if not version.raw_file_uri:
        raise ValueError(f"dataset version {version.id} has no raw_file_uri")
    path = Path(version.raw_file_uri)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        source_type = "csv"
    elif suffix in {".xlsx", ".xls"}:
        source_type = "excel"
    else:
        raise ValueError(f"unsupported file extension: {suffix}")
    return DataSourceConfig(source_type=source_type, path=path)


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (float, int)):
        if np.isnan(value) or np.isinf(value):
            return None
        return float(value)
    try:
        v = float(value)
        if np.isnan(v) or np.isinf(v):
            return None
        return v
    except Exception:
        return None


def _build_quality_report(raw_frame: pd.DataFrame, processed_frame: pd.DataFrame) -> dict[str, Any]:
    missing_by_column = {column: int(value) for column, value in raw_frame.isna().sum().to_dict().items()}
    total_cells = int(raw_frame.shape[0] * raw_frame.shape[1]) if raw_frame.shape[1] > 0 else 0
    total_missing = int(sum(missing_by_column.values()))
    numeric_frame = raw_frame.select_dtypes(include=["number"])

    outlier_counts: dict[str, int] = {}
    distribution: dict[str, dict[str, float | None]] = {}
    for column in numeric_frame.columns:
        series = numeric_frame[column].dropna()
        if series.empty:
            outlier_counts[column] = 0
            distribution[column] = {
                "min": None,
                "max": None,
                "mean": None,
                "std": None,
                "p50": None,
            }
            continue
        q1 = series.quantile(0.25)
        q3 = series.quantile(0.75)
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        outlier_counts[column] = int(((series < lower) | (series > upper)).sum())
        distribution[column] = {
            "min": _safe_float(series.min()),
            "max": _safe_float(series.max()),
            "mean": _safe_float(series.mean()),
            "std": _safe_float(series.std(ddof=0)),
            "p50": _safe_float(series.median()),
        }

    return {
        "row_count_raw": int(len(raw_frame)),
        "row_count_processed": int(len(processed_frame)),
        "column_count": int(raw_frame.shape[1]),
        "missing": {
            "total_missing": total_missing,
            "missing_ratio": _safe_float(total_missing / total_cells) if total_cells else 0.0,
            "by_column": missing_by_column,
        },
        "outliers": {
            "method": "iqr_1.5",
            "by_column": outlier_counts,
        },
        "distribution": distribution,
        "generated_at": datetime.now(UTC).isoformat(),
    }


async def _next_model_version_no(session: AsyncSession, model_name: str) -> str:
    stmt = select(func.count(ModelVersion.id)).where(ModelVersion.model_name == model_name)
    count = (await session.execute(stmt)).scalar_one()
    return str(int(count) + 1)


def _read_prediction_input(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    raise ValueError(f"unsupported prediction input file extension: {suffix}")


def _to_input_chunks(
    frame: pd.DataFrame,
    *,
    time_column: str,
    value_columns: list[str],
    chunk_size: int,
) -> list[list[dict[str, Any]]]:
    if time_column not in frame.columns:
        raise ValueError(f"time column {time_column} not found in input")

    rows: list[dict[str, Any]] = []
    safe_columns = [col for col in value_columns if col in frame.columns]
    for _, row in frame.iterrows():
        ts = pd.to_datetime(row[time_column], utc=True)
        values = {col: float(row[col]) for col in safe_columns if pd.notnull(row[col])}
        rows.append({"ts": ts.isoformat().replace("+00:00", "Z"), "values": values})

    if len(rows) <= chunk_size:
        return [rows]
    return [rows[idx : idx + chunk_size] for idx in range(0, len(rows), chunk_size)]


def _write_prediction_csv(file_path: Path, rows: list[dict[str, Any]]) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["ts", "series_key", "predicted_value"])
        writer.writeheader()
        writer.writerows(rows)


async def _append_task_log(
    session: AsyncSession,
    *,
    task_run_id: int,
    level: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> None:
    safe_details = None
    if details is not None:
        safe_details = json.loads(json.dumps(details, default=str))
    session.add(
        TaskLog(
            task_run_id=task_run_id,
            level=level,
            message=message,
            details=safe_details,
        )
    )


async def _run_db_preprocess(
    *,
    task_run_id: int,
    dataset_version_id: int,
    preprocess_job_id: int | None,
    preprocessing_config: dict[str, Any],
) -> dict[str, Any]:
    now = datetime.now(UTC)
    async with make_task_session()() as session:
        task_run = await session.get(TaskRun, task_run_id)
        version = await session.get(DatasetVersion, dataset_version_id)
        preprocess_job: PreprocessJob | None = None
        if preprocess_job_id is not None:
            preprocess_job = await session.get(PreprocessJob, preprocess_job_id)
        if preprocess_job is None:
            row = await session.execute(
                select(PreprocessJob)
                .where(PreprocessJob.task_run_id == task_run_id)
                .limit(1)
            )
            preprocess_job = row.scalar_one_or_none()

        if task_run is None:
            raise ValueError(f"task_run {task_run_id} does not exist")
        if version is None:
            raise ValueError(f"dataset_version {dataset_version_id} does not exist")
        if preprocess_job is None:
            raise ValueError(f"preprocess_job for task_run {task_run_id} does not exist")

        task_run.status = "running"
        task_run.started_at = now
        task_run.progress = 10.0
        preprocess_job.status = "running"
        preprocess_job.started_at = now
        await session.commit()

        try:
            service = _build_pipeline_service()
            source = _source_from_dataset_version(version)
            raw_frame = service.loader.load(source)
            pipeline_result = service.process_dataset(
                source=source,
                preprocessing=_to_pipeline_preprocessing_config(preprocessing_config),
                features=None,
                cache=None,
            )

            processed_dir = settings.processed_data_root / str(version.dataset_id) / str(version.version_no)
            processed_dir.mkdir(parents=True, exist_ok=True)
            processed_path = processed_dir / "processed.csv"
            pipeline_result.frame.to_csv(processed_path, index=False)

            quality_report = _build_quality_report(raw_frame, pipeline_result.frame)
            finished_at = datetime.now(UTC)

            version.status = "ready"
            version.processed_file_uri = str(processed_path)
            version.row_count = int(len(pipeline_result.frame))
            version.schema_snapshot = {
                **(version.schema_snapshot or {}),
                "columns": [str(column) for column in pipeline_result.frame.columns.tolist()],
                "dtypes": {key: str(value) for key, value in pipeline_result.frame.dtypes.to_dict().items()},
            }

            preprocess_job.status = "succeeded"
            preprocess_job.finished_at = finished_at
            preprocess_job.output_summary = quality_report

            task_run.status = "succeeded"
            task_run.progress = 100.0
            task_run.finished_at = finished_at
            task_run.result_snapshot = {
                "dataset_version_id": version.id,
                "processed_file_uri": str(processed_path),
                "row_count": int(len(pipeline_result.frame)),
                "quality_report": quality_report,
            }
            await session.commit()

            return {
                "status": "ok",
                "task_run_id": task_run_id,
                "dataset_version_id": dataset_version_id,
                "processed_file_uri": str(processed_path),
                "metadata": pipeline_result.metadata,
                "quality_report": quality_report,
            }
        except Exception as exc:
            finished_at = datetime.now(UTC)
            version.status = "failed"
            preprocess_job.status = "failed"
            preprocess_job.finished_at = finished_at
            preprocess_job.output_summary = {"error": str(exc)}
            task_run.status = "failed"
            task_run.finished_at = finished_at
            task_run.error_code = "90001"
            task_run.error_message = str(exc)
            await session.commit()
            raise


@celery_app.task(name="app.tasks.ping")
def ping() -> dict[str, str]:
    return {
        "status": "ok",
        "timestamp": datetime.now(UTC).isoformat(),
    }


@celery_app.task(name="app.tasks.preprocess_dataset")
def preprocess_dataset(
    source_config: dict[str, Any] | None = None,
    preprocessing_config: dict[str, Any] | None = None,
    feature_config: dict[str, Any] | None = None,
    cache_key: str | None = None,
    cache_ttl_seconds: int | None = None,
    task_run_id: int | None = None,
    dataset_version_id: int | None = None,
    preprocess_job_id: int | None = None,
) -> dict[str, Any]:
    # New mode: task is bound to dataset version records in database.
    if task_run_id is not None and dataset_version_id is not None:
        config_payload = preprocessing_config or {}
        return asyncio.run(
            _run_db_preprocess(
                task_run_id=task_run_id,
                dataset_version_id=dataset_version_id,
                preprocess_job_id=preprocess_job_id,
                preprocessing_config=config_payload,
            )
        )

    # Legacy mode: direct pipeline task kept for backward compatibility.
    if source_config is None or preprocessing_config is None:
        raise ValueError("source_config and preprocessing_config are required")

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


async def _run_db_train(self: Any, *, training_job_id: int) -> dict[str, Any]:
    now = datetime.now(UTC)
    async with make_task_session()() as session:
        row = await session.execute(
            select(TrainingJob)
            .options(
                selectinload(TrainingJob.dataset_version),
                selectinload(TrainingJob.task_run),
            )
            .where(TrainingJob.id == training_job_id)
        )
        training_job = row.scalar_one_or_none()
        if training_job is None:
            raise ValueError(f"training_job {training_job_id} does not exist")
        dataset_version = training_job.dataset_version
        task_run = training_job.task_run
        if dataset_version is None:
            raise ValueError(f"dataset_version {training_job.dataset_version_id} does not exist")
        if task_run is None:
            raise ValueError(f"task_run {training_job.task_run_id} does not exist")

        training_job.status = "running"
        training_job.started_at = now
        task_run.status = "running"
        task_run.started_at = now
        task_run.progress = 10.0
        await session.commit()
        self.update_state(state="PROGRESS", meta={"progress": 10.0, "training_job_id": training_job_id})

        try:
            if dataset_version.status != "ready":
                raise ValueError(f"dataset version {dataset_version.id} is not ready")

            task_run.progress = 25.0
            await session.commit()
            self.update_state(state="PROGRESS", meta={"progress": 25.0, "training_job_id": training_job_id})

            dataset_ref = {
                "dataset_version_id": dataset_version.id,
                "dataset_id": dataset_version.dataset_id,
                "processed_file_uri": dataset_version.processed_file_uri,
                "raw_file_uri": dataset_version.raw_file_uri,
                "time_column": dataset_version.time_column,
                "target_columns": dataset_version.target_columns,
                "feature_columns": dataset_version.feature_columns,
            }

            model_name = training_job.model_type
            version_no = await _next_model_version_no(session, model_name)
            model_dir = settings.model_root / model_name / version_no
            adapter_result = train_with_adapter(
                model_type=training_job.model_type,
                dataset_ref=dataset_ref,
                train_config=training_job.train_config or {},
                runtime_config=training_job.runtime_config or {},
                output_dir=model_dir,
            )

            task_run.progress = 80.0
            await session.commit()
            self.update_state(state="PROGRESS", meta={"progress": 80.0, "training_job_id": training_job_id})

            model_version = ModelVersion(
                training_job_id=training_job.id,
                model_name=model_name,
                model_type=training_job.model_type,
                version_no=version_no,
                status="ready",
                model_file_uri=adapter_result.get("model_file_uri"),
                config_snapshot_uri=adapter_result.get("config_snapshot_uri"),
                train_metrics_snapshot=adapter_result.get("train_metrics"),
                framework=adapter_result.get("framework"),
                framework_version=adapter_result.get("framework_version"),
            )
            session.add(model_version)
            await session.flush()

            finished_at = datetime.now(UTC)
            training_job.best_model_version_id = model_version.id
            training_job.status = "succeeded"
            training_job.finished_at = finished_at

            task_run.status = "succeeded"
            task_run.progress = 100.0
            task_run.finished_at = finished_at
            task_run.result_snapshot = {
                "training_job_id": training_job.id,
                "model_version_id": model_version.id,
                "model_file_uri": model_version.model_file_uri,
                "metrics": model_version.train_metrics_snapshot,
            }
            await session.commit()
            self.update_state(state="PROGRESS", meta={"progress": 100.0, "training_job_id": training_job_id})

            return {
                "status": "ok",
                "training_job_id": training_job.id,
                "model_version_id": model_version.id,
                "model_file_uri": model_version.model_file_uri,
                "metrics": model_version.train_metrics_snapshot,
            }
        except Exception as exc:
            finished_at = datetime.now(UTC)
            training_job.status = "failed"
            training_job.finished_at = finished_at
            task_run.status = "failed"
            task_run.finished_at = finished_at
            task_run.error_code = "90001"
            task_run.error_message = str(exc)
            await session.commit()
            raise


@celery_app.task(name="app.tasks.train_model", bind=True)
def train_model(self, training_job_id: int) -> dict[str, Any]:
    return asyncio.run(_run_db_train(self, training_job_id=training_job_id))


async def _run_db_batch_predict(self: Any, *, prediction_job_id: int) -> dict[str, Any]:
    now = datetime.now(UTC)
    async with make_task_session()() as session:
        row = await session.execute(
            select(PredictionJob)
            .options(
                selectinload(PredictionJob.task_run),
                selectinload(PredictionJob.model_version),
                selectinload(PredictionJob.dataset_version),
            )
            .where(PredictionJob.id == prediction_job_id)
        )
        job = row.scalar_one_or_none()
        if job is None:
            raise ValueError(f"prediction_job {prediction_job_id} does not exist")
        task_run = job.task_run
        model_version = job.model_version
        if task_run is None:
            raise ValueError(f"task_run {job.task_run_id} does not exist")
        if model_version is None:
            raise ValueError(f"model_version {job.model_version_id} does not exist")

        job.status = "running"
        job.started_at = now
        task_run.status = "running"
        task_run.started_at = now
        task_run.progress = 5.0
        await _append_task_log(
            session,
            task_run_id=task_run.id,
            level="info",
            message="batch prediction started",
            details={"prediction_job_id": job.id},
        )
        await session.commit()
        self.update_state(state="PROGRESS", meta={"progress": 5.0, "prediction_job_id": prediction_job_id})

        try:
            if model_version.status != "ready":
                raise ValueError(f"model version {model_version.id} is not ready")

            predict_config = dict(job.predict_config or {})
            chunk_size = max(1, int(predict_config.get("chunk_size", 500)))

            if job.dataset_version is not None:
                raw_source_uri = job.dataset_version.processed_file_uri or job.dataset_version.raw_file_uri
                if not raw_source_uri:
                    raise ValueError("dataset version has no readable file uri")
                source_path = Path(raw_source_uri)
                time_column = str(predict_config.get("time_column") or job.dataset_version.time_column)
                default_columns = list(job.dataset_version.target_columns) + list(job.dataset_version.feature_columns or [])
            elif job.input_file_uri:
                source_path = Path(job.input_file_uri)
                time_column = str(predict_config.get("time_column", "ts"))
                default_columns = list(predict_config.get("value_columns") or [])
            else:
                raise ValueError("prediction job requires dataset_version_id or input_file_uri")

            if not source_path.exists():
                raise ValueError(f"prediction input file does not exist: {source_path}")

            frame = _read_prediction_input(source_path)
            value_columns = list(predict_config.get("value_columns") or default_columns)
            if not value_columns:
                value_columns = [col for col in frame.columns if col != time_column]
            chunks = _to_input_chunks(
                frame=frame,
                time_column=time_column,
                value_columns=value_columns,
                chunk_size=chunk_size,
            )

            model_ref = {
                "model_file_uri": model_version.model_file_uri,
                "config_snapshot_uri": model_version.config_snapshot_uri,
            }
            output_rows: list[dict[str, Any]] = []
            metric_values: dict[str, list[float]] = {}
            warnings: set[str] = set()

            for idx, chunk in enumerate(chunks):
                result = _get_tslib_adapter().predict(
                    model_type=model_version.model_type,
                    model_ref=model_ref,
                    input_data=chunk,
                    predict_config=predict_config,
                )
                warnings.update(result.warnings)
                for metric_key, metric_val in result.summary_metrics.items():
                    try:
                        metric_values.setdefault(metric_key, []).append(float(metric_val))
                    except Exception:
                        continue

                for point in result.prediction_points:
                    point_ts = datetime.fromisoformat(str(point["ts"]).replace("Z", "+00:00"))
                    predicted_value = float(point["value"])
                    series_key = f"chunk_{idx}"
                    session.add(
                        PredictionPoint(
                            prediction_job_id=job.id,
                            ts=point_ts,
                            series_key=series_key,
                            predicted_value=predicted_value,
                        )
                    )
                    output_rows.append(
                        {
                            "ts": point_ts.isoformat().replace("+00:00", "Z"),
                            "series_key": series_key,
                            "predicted_value": predicted_value,
                        }
                    )

                progress = 20.0 + (idx + 1) / max(1, len(chunks)) * 70.0
                task_run.progress = float(progress)
                await session.commit()
                self.update_state(
                    state="PROGRESS",
                    meta={"progress": float(progress), "prediction_job_id": prediction_job_id},
                )

            summary_metrics = {
                key: float(sum(values) / len(values))
                for key, values in metric_values.items()
                if values
            }
            result_path = settings.prediction_root / str(job.id) / "result.csv"
            _write_prediction_csv(result_path, output_rows)

            finished_at = datetime.now(UTC)
            job.result_summary = {
                "summary_metrics": summary_metrics,
                "warnings": sorted(warnings),
                "count": len(output_rows),
                "generated_at": finished_at.isoformat(),
            }
            job.result_file_uri = str(result_path)
            job.status = "succeeded"
            job.finished_at = finished_at

            task_run.status = "succeeded"
            task_run.progress = 100.0
            task_run.finished_at = finished_at
            task_run.result_snapshot = {
                "prediction_job_id": job.id,
                "result_file_uri": str(result_path),
                "summary_metrics": summary_metrics,
                "count": len(output_rows),
            }
            await _append_task_log(
                session,
                task_run_id=task_run.id,
                level="info",
                message="batch prediction finished",
                details={"prediction_job_id": job.id, "count": len(output_rows)},
            )
            await session.commit()
            self.update_state(state="PROGRESS", meta={"progress": 100.0, "prediction_job_id": prediction_job_id})
            return {
                "status": "ok",
                "prediction_job_id": job.id,
                "result_file_uri": str(result_path),
                "summary_metrics": summary_metrics,
                "count": len(output_rows),
            }
        except Exception as exc:
            finished_at = datetime.now(UTC)
            job.status = "failed"
            job.finished_at = finished_at
            task_run.status = "failed"
            task_run.finished_at = finished_at
            task_run.error_code = "90001"
            task_run.error_message = str(exc)
            await _append_task_log(
                session,
                task_run_id=task_run.id,
                level="error",
                message="batch prediction failed",
                details={"prediction_job_id": job.id, "error": str(exc)},
            )
            await session.commit()
            raise


@celery_app.task(name="app.tasks.batch_predict", bind=True)
def batch_predict(self, prediction_job_id: int) -> dict[str, Any]:
    return asyncio.run(_run_db_batch_predict(self, prediction_job_id=prediction_job_id))
