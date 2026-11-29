import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class BEASTError(Exception):
    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details


class UnauthorizedError(BEASTError):
    status_code = 401
    code = "UNAUTHORIZED"


class ForbiddenError(BEASTError):
    status_code = 403
    code = "FORBIDDEN"


class NotFoundError(BEASTError):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(BEASTError):
    status_code = 409
    code = "CONFLICT"


class InvalidStateTransitionError(BEASTError):
    status_code = 409
    code = "INVALID_STATE_TRANSITION"


class PolicyDeniedError(BEASTError):
    status_code = 403
    code = "POLICY_DENIED"


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


def _error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    payload: dict[str, Any] = {
        "code": code,
        "message": message,
        "correlation_id": _correlation_id(request),
    }
    if details is not None:
        payload["details"] = details
    return JSONResponse(status_code=status_code, content=payload)


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(BEASTError)
    async def beast_error_handler(request: Request, exc: BEASTError) -> JSONResponse:
        code = exc.code
        if isinstance(exc.details, dict):
            detailed_code = exc.details.get("code")
            if isinstance(detailed_code, str) and detailed_code:
                code = detailed_code
        return _error_response(
            request,
            exc.status_code,
            code,
            exc.message,
            exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        safe_errors = [
            {
                "field": ".".join(str(part) for part in error.get("loc", [])),
                "message": error.get("msg", "Invalid value"),
            }
            for error in exc.errors()
        ]
        return _error_response(
            request,
            422,
            "VALIDATION_ERROR",
            "Request validation failed",
            {"errors": safe_errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        return _error_response(request, exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error")
        return _error_response(
            request,
            500,
            "INTERNAL_ERROR",
            "An unexpected error occurred",
        )
