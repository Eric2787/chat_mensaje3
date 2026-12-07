"""Manejadores globales de excepciones hacia el formato JSON normalizado."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.exceptions import GatewayError, build_error_response
from app.logging_config import CORRELATION_ID_CTX, log_event


def register_exception_handlers(app: FastAPI, logger: logging.Logger) -> None:
    """Registra manejadores normalizados sin exponer trazas ni IPs internas."""

    @app.exception_handler(GatewayError)
    async def handle_gateway_error(request: Request, exc: GatewayError) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", CORRELATION_ID_CTX.get())
        return build_error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            correlation_id=correlation_id,
            details=exc.details,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", CORRELATION_ID_CTX.get())
        details = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", ())),
                "reason": str(err.get("msg", "valor invalido")),
            }
            for err in exc.errors()
        ]
        return build_error_response(
            status_code=422,
            code="VALIDATION_ERROR",
            message="Los datos enviados en la peticion no son validos.",
            correlation_id=correlation_id,
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", CORRELATION_ID_CTX.get())
        return build_error_response(
            status_code=exc.status_code,
            code=f"HTTP_{exc.status_code}",
            message=str(exc.detail) if exc.detail else "Error HTTP en el Gateway.",
            correlation_id=correlation_id,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", CORRELATION_ID_CTX.get())
        log_event(
            logger,
            logging.ERROR,
            "gateway_unhandled_exception",
            f"Error interno no controlado: {type(exc).__name__}",
            method=request.method,
            path=request.url.path,
            status_code=500,
            result="error",
            correlation_id=correlation_id,
        )
        return build_error_response(
            status_code=500,
            code="INTERNAL_GATEWAY_ERROR",
            message="Error interno al procesar la solicitud.",
            correlation_id=correlation_id,
        )
