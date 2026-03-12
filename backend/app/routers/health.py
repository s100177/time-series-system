from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import redis.asyncio as redis
from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.celery_app import celery_app
from app.config import get_settings
from app.database import get_async_session
from app.models.dataset_version import DatasetVersion
from app.models.model_version import ModelVersion
from app.models.prediction_job import PredictionJob
from app.models.task_run import TaskRun
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse


settings = get_settings()
router = APIRouter()


async def _db_check(session: AsyncSession) -> dict[str, object]:
    started = time.perf_counter()
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        return {"ok": False, "error": str(exc), "latency_ms": round((time.perf_counter() - started) * 1000, 2)}
    return {"ok": True, "latency_ms": round((time.perf_counter() - started) * 1000, 2)}


async def _redis_check() -> dict[str, object]:
    started = time.perf_counter()
    client = redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)
    try:
        pong = await client.ping()
        return {"ok": bool(pong), "latency_ms": round((time.perf_counter() - started) * 1000, 2)}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "latency_ms": round((time.perf_counter() - started) * 1000, 2)}
    finally:
        await client.aclose()


@router.get("/healthz", response_model=AppResponse[dict[str, object]])
async def healthz(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[dict[str, object]]:
    db = await _db_check(session)
    cache = await _redis_check()
    overall = "ok" if db["ok"] and cache["ok"] else "degraded"
    return AppResponse(
        data={
            "status": overall,
            "timestamp": datetime.now(UTC).isoformat(),
            "components": {"db": db, "redis": cache},
        },
        request_id=request.state.request_id,
    )


@router.get("/readyz", response_model=AppResponse[dict[str, object]])
async def readyz(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[dict[str, object]]:
    db = await _db_check(session)
    cache = await _redis_check()
    ready = bool(db["ok"] and cache["ok"])
    return AppResponse(
        data={
            "status": "ready" if ready else "not_ready",
            "ready": ready,
            "components": {"db": db, "redis": cache},
            "timestamp": datetime.now(UTC).isoformat(),
        },
        request_id=request.state.request_id,
    )


@router.get("/metrics/summary", response_model=AppResponse[dict[str, object]])
async def metrics_summary(
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[dict[str, object]]:
    one_hour_ago = datetime.now(UTC) - timedelta(hours=1)
    today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)

    total_tasks = int((await session.execute(select(func.count(TaskRun.id)))).scalar_one())
    task_total_today = int(
        (await session.execute(select(func.count(TaskRun.id)).where(TaskRun.created_at >= today_start))).scalar_one()
    )
    succeeded_today = int(
        (
            await session.execute(
                select(func.count(TaskRun.id)).where(
                    TaskRun.created_at >= today_start,
                    TaskRun.status == "succeeded",
                )
            )
        ).scalar_one()
    )
    queued_tasks = int((await session.execute(select(func.count(TaskRun.id)).where(TaskRun.status == "queued"))).scalar_one())
    running_tasks = int((await session.execute(select(func.count(TaskRun.id)).where(TaskRun.status == "running"))).scalar_one())
    failed_tasks = int((await session.execute(select(func.count(TaskRun.id)).where(TaskRun.status == "failed"))).scalar_one())
    tasks_last_hour = int(
        (
            await session.execute(select(func.count(TaskRun.id)).where(TaskRun.created_at >= one_hour_ago))
        ).scalar_one()
    )
    failed_last_hour = int(
        (
            await session.execute(
                select(func.count(TaskRun.id)).where(TaskRun.created_at >= one_hour_ago, TaskRun.status == "failed")
            )
        ).scalar_one()
    )

    prediction_jobs = int((await session.execute(select(func.count(PredictionJob.id)))).scalar_one())
    ready_models = int((await session.execute(select(func.count(ModelVersion.id)).where(ModelVersion.status == "ready"))).scalar_one())
    ready_datasets = int((await session.execute(select(func.count(DatasetVersion.id)).where(DatasetVersion.status == "ready"))).scalar_one())

    workers = celery_app.control.inspect(timeout=1.0).ping() or {}
    active_workers = len(workers)

    return AppResponse(
        data={
            "task_total_today": task_total_today,
            "task_success_rate": round((succeeded_today / task_total_today), 4) if task_total_today else 0.0,
            "task_failed_rate": round((failed_last_hour / tasks_last_hour), 4) if tasks_last_hour else 0.0,
            "queued_tasks": queued_tasks,
            "running_tasks": running_tasks,
            "failed_tasks": failed_tasks,
            "total_tasks": total_tasks,
            "prediction_jobs": prediction_jobs,
            "ready_models": ready_models,
            "ready_datasets": ready_datasets,
            "active_workers": active_workers,
            "window": "1h",
        },
        request_id=request.state.request_id,
    )
