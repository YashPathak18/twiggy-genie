"""One error shape for every REST response."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.errors import AppError


async def handle_app_error(_: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, AppError):
        raise error
    headers = {}
    if error.status_code == 401:
        headers["WWW-Authenticate"] = "Bearer"
    elif error.status_code == 429:
        headers["Retry-After"] = "60"
    body: dict[str, dict[str, Any]] = {"error": {"code": error.code, "message": error.message}}
    if error.details:
        body["error"]["details"] = error.details
    return JSONResponse(body, status_code=error.status_code, headers=headers)


async def handle_validation_error(_: Request, error: Exception) -> JSONResponse:
    """Report which field failed, never the submitted value: it may be a password."""
    if not isinstance(error, RequestValidationError):
        raise error
    details = [
        {"field": ".".join(str(part) for part in item["loc"]), "message": item["msg"]}
        for item in error.errors()
    ]
    body = {"error": {"code": "invalid_input", "message": "Invalid request.", "details": details}}
    return JSONResponse(body, status_code=422)


async def handle_unexpected_error(_: Request, __: Exception) -> JSONResponse:
    """Never leak tracebacks or internal details to API callers."""
    body = {"error": {"code": "internal_error", "message": "Internal server error."}}
    return JSONResponse(body, status_code=500)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
