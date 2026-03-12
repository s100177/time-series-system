from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.auth import create_access_token, hash_password
from app.error_handlers import BusinessException
from app.models.users import User
from app.routers import auth as auth_router
from app.schemas.auth import LoginRequest, RefreshRequest, UserClaims
from app.schemas.model import ModelRead
from app.schemas.dataset import DatasetRead
from app.services.model_service import ModelService
from app.services.store import InMemoryStore


class FakeScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class FakeSession:
    def __init__(self, user: User | None = None):
        self.user = user
        self.added: list[object] = []
        self.commit = AsyncMock()

    async def execute(self, stmt):
        return FakeScalarResult(self.user)

    async def get(self, model, key):
        return self.user

    def add(self, obj) -> None:
        self.added.append(obj)


def _request() -> SimpleNamespace:
    return SimpleNamespace(
        state=SimpleNamespace(request_id="req-auth"),
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"user-agent": "pytest"},
    )


@pytest.mark.anyio
async def test_auth_login_refresh_and_me_flow() -> None:
    user = User(
        id=1,
        email="user@example.com",
        hashed_password=hash_password("secret"),
        role="admin",
        is_active=True,
        created_at=datetime.now(UTC),
    )
    session = FakeSession(user)

    login_response = await auth_router.login(
        _request(),
        LoginRequest(email="user@example.com", password="secret"),
        session=session,
    )
    assert login_response.data is not None
    assert login_response.data.token_type == "bearer"

    refresh_response = await auth_router.refresh_token(
        _request(),
        RefreshRequest(refresh_token=create_access_token({"sub": user.email, "uid": user.id})),
        session=session,
    )
    assert refresh_response.data is not None
    assert refresh_response.data.access_token

    me_response = await auth_router.me(
        _request(),
        UserClaims(sub=user.email, uid=user.id, email=user.email, role=user.role),
        session=session,
    )
    assert me_response.data is not None
    assert me_response.data.email == "user@example.com"
    assert any(item.__class__.__name__ == "AuditLog" for item in session.added)


@pytest.mark.anyio
async def test_auth_login_rejects_invalid_credentials() -> None:
    user = User(
        id=1,
        email="user@example.com",
        hashed_password=hash_password("secret"),
        role="admin",
        is_active=True,
        created_at=datetime.now(UTC),
    )
    session = FakeSession(user)

    with pytest.raises(BusinessException) as exc_info:
        await auth_router.login(
            _request(),
            LoginRequest(email="user@example.com", password="wrong"),
            session=session,
        )
    assert exc_info.value.code == 20001
    assert exc_info.value.status_code == 401
    assert exc_info.value.message == "invalid email or password"


@pytest.mark.anyio
async def test_auth_login_rejects_corrupted_password_hash() -> None:
    user = User(
        id=1,
        email="user@example.com",
        hashed_password="pbkdf2_sha256$bad*$bad*",
        role="admin",
        is_active=True,
        created_at=datetime.now(UTC),
    )
    session = FakeSession(user)

    with pytest.raises(BusinessException) as exc_info:
        await auth_router.login(
            _request(),
            LoginRequest(email="user@example.com", password="secret"),
            session=session,
        )
    assert exc_info.value.code == 20001
    assert exc_info.value.status_code == 401
    assert exc_info.value.message == "invalid email or password"


@pytest.mark.anyio
async def test_inmemory_store_and_model_service_roundtrip() -> None:
    await InMemoryStore.reset()
    model_service = ModelService()

    dataset = await InMemoryStore.add_dataset(
        DatasetRead(
            id=0,
            name="ds",
            description="demo",
            status="ready",
            owner_id=1,
            current_version_id=1,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            versions=[],
        )
    )
    assert dataset.id == 1
    assert await InMemoryStore.get_dataset(1) is not None

    model = await model_service.create_model(
        SimpleNamespace(
            model_name="forecast",
            model_type="informer",
            version_no="1.0.0",
            train_config={"epochs": 1},
        )
    )
    assert model.id == 1
    models = await model_service.list_models()
    assert len(models) == 1
    assert await model_service.get_model(1) is not None

    with pytest.raises(ValueError):
        await model_service.create_model(
            SimpleNamespace(
                model_name="forecast",
                model_type="lstm",
                version_no="1.0.0",
                train_config={},
            )
        )
