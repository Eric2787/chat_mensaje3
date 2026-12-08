"""Manejadores normalizados de errores HTTP para DATABASE_SERVICE_P1."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.domain.exceptions.db_exceptions import DatabaseDomainError
from app.infrastructure.logging.logger import log_structured
from app.utils.correlation import get_correlation_id, get_request_id
from app.utils.metrics import metrics_registry


def build_error_payload(
    code: str,
    message: str,
    correlation_id: str,
    details: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Construye el cuerpo JSON normalizado de error."""
    return {
        "error": {
            "code": code,
            "message": message,
            "correlation_id": correlation_id,
            "details": details or [],
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Registra los manejadores de excepciones de dominio, validacion y sistema."""

    @app.exception_handler(DatabaseDomainError)
    async def handle_domain_error(request: Request, exc: DatabaseDomainError) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", get_correlation_id())
        request_id = getattr(request.state, "request_id", get_request_id())
        metrics_registry.inc("db_errors_total", {"code": exc.code})
        if exc.status_code >= 500 and hasattr(request.app.state, "logger"):
            log_structured(
                request.app.state.logger,
                logging.ERROR,
                "db_backend_error",
                correlation_id=correlation_id,
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                status_code=exc.status_code,
                result="FAILURE",
                error_code=exc.code,
                error_message=exc.message[:300],
            )
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                code=exc.code,
                message=exc.message,
                correlation_id=correlation_id,
                details=exc.details,
            ),
            headers={"X-Correlation-ID": correlation_id, "X-Request-ID": request_id},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", get_correlation_id())
        request_id = getattr(request.state, "request_id", get_request_id())
        details = [
            {
                "field": ".".join(str(part) for part in err.get("loc", [])),
                "message": str(err.get("msg", "Invalid input")),
                "type": str(err.get("type", "validation_error")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=build_error_payload(
                code="VALIDATION_ERROR",
                message="Error de validacion en la peticion.",
                correlation_id=correlation_id,
                details=details,
            ),
            headers={"X-Correlation-ID": correlation_id, "X-Request-ID": request_id},
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", get_correlation_id())
        request_id = getattr(request.state, "request_id", get_request_id())
        code = "HTTP_ERROR"
        message = str(exc.detail)
        details: list[dict[str, Any]] = []
        if isinstance(exc.detail, dict):
            code = str(exc.detail.get("code", code))
            message = str(exc.detail.get("message", message))
            raw_details = exc.detail.get("details")
            if isinstance(raw_details, list):
                details = raw_details
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                code=code,
                message=message,
                correlation_id=correlation_id,
                details=details,
            ),
            headers={"X-Correlation-ID": correlation_id, "X-Request-ID": request_id},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", get_correlation_id())
        request_id = getattr(request.state, "request_id", get_request_id())
        metrics_registry.inc("db_errors_total", {"code": "INTERNAL_SERVER_ERROR"})
        if hasattr(request.app.state, "logger"):
            log_structured(
                request.app.state.logger,
                logging.ERROR,
                "db_unhandled_exception",
                correlation_id=correlation_id,
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                status_code=500,
                result="FAILURE",
                exception_type=type(exc).__name__,
                error_message=str(exc)[:300],
            )
        return JSONResponse(
            status_code=500,
            content=build_error_payload(
                code="INTERNAL_SERVER_ERROR",
                message="Error interno inesperado en DATABASE_SERVICE_P1.",
                correlation_id=correlation_id,
                details=[],
            ),
            headers={"X-Correlation-ID": correlation_id, "X-Request-ID": request_id},
        )
