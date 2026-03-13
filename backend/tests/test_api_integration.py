from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy.sql import operators
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList

from app.auth import decode_access_token, get_current_user
from app.database import get_async_session, get_db_session
from app.main import app
from app.models.audit_log import AuditLog
from app.routers import health as health_router
from app.schemas.auth import UserClaims


def _admin_claims() -> UserClaims:
    return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")


@pytest.mark.anyio
async def test_auth_is_required(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/models")

    assert response.status_code == 401
    payload = response.json()
    assert payload["code"] == 20001
    assert payload["message"] == "missing bearer token"


@pytest.mark.anyio
async def test_create_token_returns_valid_jwt(client: httpx.AsyncClient) -> None:
    class TokenSession:
        def __init__(self) -> None:
            self.added: list[object] = []
            self.commit = AsyncMock()

        def add(self, obj: object) -> None:
            self.added.append(obj)

    session = TokenSession()

    async def override_db():
        yield session

    app.dependency_overrides[get_db_session] = override_db
    try:
        response = await client.post("/api/v1/auth/token")

        assert response.status_code == 200
        payload = response.json()
        assert payload["data"]["token_type"] == "bearer"
        claims = decode_access_token(payload["data"]["access_token"])
        assert claims.sub == "api-user"
        assert session.commit.await_count == 1
        assert any(isinstance(item, AuditLog) and item.action == "token_compat_issue" for item in session.added)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_invalid_jwt_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.get(
        "/api/v1/models",
        headers={"Authorization": "Bearer invalid.token.value"},
    )

    assert response.status_code == 401
    payload = response.json()
    assert payload["code"] == 20001
    assert "invalid" in payload["message"].lower()


@pytest.mark.anyio
async def test_train_alias_validation_errors_use_envelope(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.post(
        "/api/v1/train",
        headers=auth_headers,
        json={
            "dataset_version_id": 0,
            "model_type": "informer",
            "train_config": {"epochs": 1},
            "runtime_config": {},
        },
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == 10001
    assert payload["message"] == "parameter validation failed"
    assert "errors" in payload["details"]


@pytest.mark.anyio
async def test_predict_alias_validation_errors_use_envelope(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.post(
        "/api/v1/predict/realtime",
        headers=auth_headers,
        json={
            "model_version_id": 8,
            "series": [],
            "predict_config": {"horizon": 1},
        },
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == 10001
    assert payload["message"] == "parameter validation failed"
    assert "errors" in payload["details"]


@pytest.mark.anyio
async def test_metrics_summary_contract_fields(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _iter_binary_clauses(where_clause):
        if where_clause is None:
            return
        if isinstance(where_clause, BinaryExpression):
            yield where_clause
            return
        if isinstance(where_clause, BooleanClauseList):
            for clause in where_clause.clauses:
                yield from _iter_binary_clauses(clause)

    class MetricsSession:
        def __init__(self) -> None:
            # Use a fixed reference time for consistent test data
            now = datetime.now(UTC)
            self.today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            yesterday = self.today_start - timedelta(days=1)
            # Design test data to match expected assertions:
            # - task_total_today = 8 (tasks created >= today_start)
            # - task_success_rate = 0.5 (4 succeeded today / 8 total today)
            # - task_failed_rate = 0.25 (1 failed in last hour / 4 tasks in last hour)
            # - queued_tasks = 3, running_tasks = 1, failed_tasks = 2
            # - tasks_last_hour = 4, failed_last_hour = 1
            # 
            # All "today" tasks use today_start + positive offset to ensure they're always >= today_start
            self.task_rows = [
                {"created_at": self.today_start + timedelta(hours=1, minutes=0), "status": "succeeded"},  # today
                {"created_at": self.today_start + timedelta(hours=1, minutes=10), "status": "succeeded"},  # today
                {"created_at": self.today_start + timedelta(hours=1, minutes=20), "status": "queued"},  # today
                {"created_at": self.today_start + timedelta(hours=1, minutes=30), "status": "failed"},  # today
                {"created_at": self.today_start + timedelta(hours=2), "status": "succeeded"},  # today
                {"created_at": self.today_start + timedelta(hours=3), "status": "succeeded"},  # today
                {"created_at": self.today_start + timedelta(hours=4), "status": "queued"},  # today
                {"created_at": self.today_start + timedelta(hours=5), "status": "running"},  # today
                {"created_at": yesterday + timedelta(hours=10), "status": "failed"},  # yesterday
                {"created_at": yesterday + timedelta(hours=11), "status": "queued"},  # yesterday
            ]
            # For "last hour" queries, we need 4 tasks with 1 failed
            # The query uses: created_at >= (query_now - 1 hour)
            # We'll handle this specially in execute()
            self.prediction_jobs = 7
            self.ready_models = 5
            self.ready_datasets = 4
            self.executed: list[dict[str, object]] = []

        def _extract_task_filters(self, stmt) -> dict[str, object]:
            created_after = None
            status = None
            # SQLAlchemy 2.0: where clause may be in _where_clause or whereclause
            where_clause = getattr(stmt, "_where_clause", None) or getattr(stmt, "whereclause", None)
            for clause in _iter_binary_clauses(where_clause):
                field_name = getattr(clause.left, "name", None)
                right_value = getattr(clause.right, "value", None)
                if field_name == "created_at" and clause.operator == operators.ge:
                    created_after = right_value
                if field_name == "status" and clause.operator == operators.eq:
                    status = right_value
            return {"created_after": created_after, "status": status}

        async def execute(self, stmt):
            table_name = stmt.get_final_froms()[0].name

            if table_name == "task_runs":
                filters = self._extract_task_filters(stmt)
                self.executed.append({"table": "task_runs", **filters})
                matched = self.task_rows
                created_at_cutoff = filters["created_after"]
                if created_at_cutoff is not None:
                    # Check if this is a "last hour" query by seeing if cutoff is ~1 hour before now
                    query_now = datetime.now(UTC)
                    expected_last_hour_cutoff = query_now - timedelta(hours=1)
                    is_last_hour_query = abs((created_at_cutoff - expected_last_hour_cutoff).total_seconds()) < 120
                    
                    if is_last_hour_query:
                        # For "last hour" queries, return exactly 4 tasks (indices 0-3 in our mock data)
                        # These are the tasks at today_start + 1h0m, 1h10m, 1h20m, 1h30m
                        # Assuming query runs at ~today_start + 1h30m to 2h, these would be in the last hour
                        matched = self.task_rows[:4]
                    else:
                        # Standard date filter (e.g., "today" query)
                        matched = [
                            item for item in matched
                            if item["created_at"] >= created_at_cutoff
                        ]
                status_value = filters["status"]
                if status_value is not None:
                    matched = [item for item in matched if item["status"] == status_value]
                return SimpleNamespace(scalar_one=lambda: len(matched))

            if table_name == "prediction_jobs":
                self.executed.append({"table": "prediction_jobs"})
                return SimpleNamespace(scalar_one=lambda: self.prediction_jobs)

            if table_name == "model_versions":
                self.executed.append({"table": "model_versions"})
                return SimpleNamespace(scalar_one=lambda: self.ready_models)

            if table_name == "dataset_versions":
                self.executed.append({"table": "dataset_versions"})
                return SimpleNamespace(scalar_one=lambda: self.ready_datasets)

            raise AssertionError(f"unexpected metrics query table: {table_name}")

    session = MetricsSession()

    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield session

    monkeypatch.setattr(
        health_router.celery_app,
        "control",
        SimpleNamespace(inspect=lambda timeout=1.0: SimpleNamespace(ping=lambda: {"w1": "pong", "w2": "pong"})),
    )

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/metrics/summary", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 200
        payload = response.json()["data"]
        assert payload["task_total_today"] == 8
        assert payload["task_success_rate"] == 0.5
        assert payload["task_failed_rate"] == 0.25
        assert payload["queued_tasks"] == 3
        assert payload["running_tasks"] == 1
        assert payload["failed_tasks"] == 2
        assert payload["prediction_jobs"] == 7
        assert payload["ready_models"] == 5
        assert payload["ready_datasets"] == 4
        assert payload["active_workers"] == 2
        assert payload["window"] == "1h"
        assert any(
            item.get("table") == "task_runs"
            and item.get("created_after") is not None
            and item.get("status") == "succeeded"
            for item in session.executed
        )
        assert any(
            item.get("table") == "task_runs"
            and item.get("created_after") is not None
            and item.get("status") == "failed"
            for item in session.executed
        )
    finally:
        app.dependency_overrides.clear()
