"""Manejadores normalizados de errores HTTP para ENCRYPTION_SERVICE_P1."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.domain.exceptions.crypto_exceptions import EncryptionDomainError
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
    """Registra manejadores normalizados para errores criptograficos, validacion y HTTP."""

    @app.exception_handler(EncryptionDomainError)
    async def handle_crypto_error(request: Request, exc: EncryptionDomainError) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", get_correlation_id())
        request_id = getattr(request.state, "request_id", get_request_id())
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
    async def handle_unexpected_error(request: Request, _exc: Exception) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", get_correlation_id())
        request_id = getattr(request.state, "request_id", get_request_id())
        metrics_registry.inc(
            "encryption_failures_total", {"operation": "internal", "reason": "unexpected"}
        )
        return JSONResponse(
            status_code=500,
            content=build_error_payload(
                code="INTERNAL_SERVER_ERROR",
                message="Error interno inesperado en ENCRYPTION_SERVICE_P1.",
                correlation_id=correlation_id,
                details=[],
            ),
            headers={"X-Correlation-ID": correlation_id, "X-Request-ID": request_id},
        )
