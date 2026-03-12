from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.auth import create_access_token, get_current_user, hash_password, verify_password, verify_token
from app.database import get_db_session
from app.error_handlers import BusinessException, ERROR_CODES
from app.models.audit_log import AuditLog
from app.models.users import User
from app.schemas.auth import (
    CurrentUserResponse,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
    UserClaims,
)
from app.schemas.common import AppResponse


router = APIRouter()


def _token_from_user(user: User) -> TokenResponse:
    token = create_access_token(
        {
            "sub": user.email,
            "uid": user.id,
            "email": user.email,
            "role": user.role,
        }
    )
    return TokenResponse(access_token=token)


def _extract_ip(request: Request) -> str | None:
    if request.client and request.client.host:
        return request.client.host
    return None


async def _write_audit_log(
    session: AsyncSession,
    *,
    action: str,
    request: Request,
    user: User | None = None,
    details: dict[str, object] | None = None,
) -> None:
    session.add(
        AuditLog(
            user_id=user.id if user else None,
            action=action,
            resource_type="auth",
            resource_id=str(user.id) if user else None,
            request_id=request.state.request_id,
            ip_address=_extract_ip(request),
            user_agent=request.headers.get("user-agent"),
            details=details,
        )
    )
    await session.commit()


@router.post("/login", response_model=AppResponse[TokenResponse])
async def login(
    request: Request,
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db_session),
) -> AppResponse[TokenResponse]:
    email = payload.email.strip().lower()
    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.hashed_password):
        await _write_audit_log(
            session,
            action="login_failed",
            request=request,
            details={"email": email},
        )
        raise BusinessException(
            code=ERROR_CODES["UNAUTHORIZED"].code,
            message="invalid email or password",
            status_code=ERROR_CODES["UNAUTHORIZED"].http_status,
            details={"action": "check credentials or register a new account"},
        )

    token = _token_from_user(user)
    await _write_audit_log(
        session,
        action="login",
        request=request,
        user=user,
    )
    return AppResponse(data=token, request_id=request.state.request_id)


@router.post("/refresh", response_model=AppResponse[TokenResponse])
async def refresh_token(
    request: Request,
    payload: RefreshRequest,
    session: AsyncSession = Depends(get_db_session),
) -> AppResponse[TokenResponse]:
    claims = verify_token(payload.refresh_token)
    if claims.uid is not None:
        user = await session.get(User, claims.uid)
    else:
        result = await session.execute(select(User).where(User.email == claims.sub))
        user = result.scalar_one_or_none()

    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid refresh token")

    token = _token_from_user(user)
    await _write_audit_log(
        session,
        action="refresh_token",
        request=request,
        user=user,
    )
    return AppResponse(data=token, request_id=request.state.request_id)


@router.get("/me", response_model=AppResponse[CurrentUserResponse])
async def me(
    request: Request,
    claims: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AppResponse[CurrentUserResponse]:
    user: User | None
    if claims.uid is not None:
        user = await session.get(User, claims.uid)
    else:
        result = await session.execute(select(User).where(User.email == claims.sub))
        user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="user not found")

    return AppResponse(
        data=CurrentUserResponse(
            id=user.id,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
        ),
        request_id=request.state.request_id,
    )


@router.post("/register", response_model=AppResponse[RegisterResponse], status_code=status.HTTP_201_CREATED)
async def register(
    request: Request,
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db_session),
) -> AppResponse[RegisterResponse]:
    email = payload.email.strip().lower()
    result = await session.execute(select(User).where(User.email == email))
    if result.scalar_one_or_none() is not None:
        raise BusinessException(
            code=ERROR_CODES["RESOURCE_ALREADY_EXISTS"].code,
            message="email already registered",
            status_code=ERROR_CODES["RESOURCE_ALREADY_EXISTS"].http_status,
            details={"email": email},
        )

    user = User(email=email, hashed_password=hash_password(payload.password), role="user", is_active=True)
    session.add(user)
    await session.flush()

    await _write_audit_log(
        session,
        action="register",
        request=request,
        user=user,
        details={"email": email},
    )

    return AppResponse(
        data=RegisterResponse(id=user.id, email=user.email, role=user.role, is_active=user.is_active),
        request_id=request.state.request_id,
    )


@router.post("/token", response_model=AppResponse[TokenResponse], deprecated=True)
async def create_token_compat(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> AppResponse[TokenResponse]:
    token = create_access_token({"sub": "api-user"})
    await _write_audit_log(
        session,
        action="token_compat_issue",
        request=request,
        details={"subject": "api-user", "deprecated": True},
    )
    return AppResponse(data=TokenResponse(access_token=token), request_id=request.state.request_id)
