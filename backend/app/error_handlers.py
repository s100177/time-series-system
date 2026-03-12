from __future__ import annotations

from dataclasses import dataclass

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.schemas.common import ErrorResponse


@dataclass(frozen=True)
class ErrorCode:
    code: int
    message: str
    http_status: int


ERROR_CODES: dict[str, ErrorCode] = {
    "VALIDATION_ERROR": ErrorCode(10001, "parameter validation failed", status.HTTP_422_UNPROCESSABLE_CONTENT),
    "RESOURCE_ALREADY_EXISTS": ErrorCode(10005, "resource already exists", status.HTTP_409_CONFLICT),
    "RESOURCE_NOT_FOUND": ErrorCode(10004, "resource not found", status.HTTP_404_NOT_FOUND),
    "UNAUTHORIZED": ErrorCode(20001, "unauthorized", status.HTTP_401_UNAUTHORIZED),
    "FORBIDDEN": ErrorCode(20003, "forbidden", status.HTTP_403_FORBIDDEN),
    "DATASET_VERSION_NOT_READY": ErrorCode(
        30004, "dataset version is not ready", status.HTTP_409_CONFLICT
    ),
    "PREPROCESS_TASK_ACTIVE": ErrorCode(
        30005, "preprocess task is already active for this dataset version", status.HTTP_409_CONFLICT
    ),
    "MODEL_VERSION_NOT_READY": ErrorCode(40006, "model version is not ready", status.HTTP_409_CONFLICT),
    "INVALID_PREDICTION_INPUT_LENGTH": ErrorCode(
        50003, "prediction input length is invalid", status.HTTP_422_UNPROCESSABLE_CONTENT
    ),
    "INTERNAL_ERROR": ErrorCode(90001, "internal service error", status.HTTP_500_INTERNAL_SERVER_ERROR),
}


class BusinessException(Exception):
    def __init__(
        self,
        *,
        code: int,
        message: str,
        status_code: int,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def _request_id_from(request: Request) -> str:
    return getattr(request.state, "request_id", "req_unknown")


def _error_payload(
    request: Request,
    *,
    code: int,
    message: str,
    details: dict[str, object] | None = None,
) -> ErrorResponse:
    return ErrorResponse(
        code=code,
        message=message,
        request_id=_request_id_from(request),
        details=details,
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(BusinessException)
    async def business_exception_handler(request: Request, exc: BusinessException) -> JSONResponse:
        payload = _error_payload(
            request,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        spec = ERROR_CODES["VALIDATION_ERROR"]
        payload = _error_payload(
            request,
            code=spec.code,
            message=spec.message,
            details={"errors": exc.errors(), "hint": "check required fields and parameter formats"},
        )
        return JSONResponse(status_code=spec.http_status, content=payload.model_dump())

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            spec = ERROR_CODES["UNAUTHORIZED"]
        elif exc.status_code == status.HTTP_403_FORBIDDEN:
            spec = ERROR_CODES["FORBIDDEN"]
        elif exc.status_code == status.HTTP_404_NOT_FOUND:
            spec = ERROR_CODES["RESOURCE_NOT_FOUND"]
        else:
            spec = ErrorCode(exc.status_code, str(exc.detail), exc.status_code)
        payload = _error_payload(request, code=spec.code, message=str(exc.detail or spec.message))
        return JSONResponse(status_code=spec.http_status, content=payload.model_dump())

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        spec = ERROR_CODES["VALIDATION_ERROR"]
        payload = _error_payload(
            request,
            code=spec.code,
            message=str(exc),
            details={"hint": "check required fields and parameter formats"},
        )
        return JSONResponse(status_code=spec.http_status, content=payload.model_dump())

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, _: Exception) -> JSONResponse:
        spec = ERROR_CODES["INTERNAL_ERROR"]
        payload = _error_payload(request, code=spec.code, message=spec.message)
        return JSONResponse(status_code=spec.http_status, content=payload.model_dump())
