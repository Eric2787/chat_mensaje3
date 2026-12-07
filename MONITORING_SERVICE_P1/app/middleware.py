"""Middlewares de trazabilidad, cabeceras de seguridad y manejo de errores."""

from __future__ import annotations

import logging
import re
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.exceptions import MonitoringError, build_error_response
from app.logging_config import (
    CORRELATION_ID_CTX,
    REQUEST_ID_CTX,
    SOURCE_IP_CTX,
    log_event,
)
from app.metrics import MonitoringMetricsRegistry

_SAFE_CID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


class MonitoringMiddleware(BaseHTTPMiddleware):
    """Aplica X-Correlation-ID, cabeceras de seguridad, logs JSON y metricas."""

    def __init__(
        self,
        app,  # type: ignore[no-untyped-def]
        *,
        logger: logging.Logger,
        metrics: MonitoringMetricsRegistry,
    ) -> None:
        """Inicializa middleware de observabilidad y seguridad."""
        super().__init__(app)
        self._logger = logger
        self._metrics = metrics

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Registra la peticion HTTP con los 14 campos y aplica cabeceras seguras."""
        raw_cid = request.headers.get("X-Correlation-ID", "").strip()
        correlation_id = raw_cid if _SAFE_CID_PATTERN.match(raw_cid) else str(uuid.uuid4())
        request_id = str(uuid.uuid4())
        source_ip = request.client.host if request.client and request.client.host else "unknown"

        cid_tok = CORRELATION_ID_CTX.set(correlation_id)
        req_tok = REQUEST_ID_CTX.set(request_id)
        ip_tok = SOURCE_IP_CTX.set(source_ip)

        request.state.correlation_id = correlation_id
        request.state.request_id = request_id
        request.state.source_ip = source_ip

        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Correlation-ID"] = correlation_id
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Cache-Control"] = "no-store"
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
            if "server" in response.headers:
                del response.headers["server"]
            return response
        finally:
            duration_ms = (time.perf_counter() - started) * 1000.0
            self._metrics.record_http_request(request.method, request.url.path, status_code)
            log_event(
                self._logger,
                logging.INFO if status_code < 500 else logging.ERROR,
                "monitoring_http_request",
                f"{request.method} {request.url.path} -> {status_code}",
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                duration_ms=duration_ms,
                result="ok" if status_code < 400 else "error",
                source_ip=source_ip,
                correlation_id=correlation_id,
                request_id=request_id,
            )
            CORRELATION_ID_CTX.reset(cid_tok)
            REQUEST_ID_CTX.reset(req_tok)
            SOURCE_IP_CTX.reset(ip_tok)


def register_exception_handlers(app: FastAPI, logger: logging.Logger) -> None:
    """Registra manejadores globales con formato de error normalizado."""

    @app.exception_handler(MonitoringError)
    async def handle_monitoring_error(
        request: Request, exc: MonitoringError
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", CORRELATION_ID_CTX.get())
        return build_error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            correlation_id=correlation_id,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", CORRELATION_ID_CTX.get())
        details = [
            {"field": ".".join(str(x) for x in err.get("loc", ())), "reason": str(err.get("msg"))}
            for err in exc.errors()
        ]
        return build_error_response(
            status_code=422,
            code="VALIDATION_ERROR",
            message="Parametros de consulta invalidos.",
            correlation_id=correlation_id,
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", CORRELATION_ID_CTX.get())
        return build_error_response(
            status_code=exc.status_code,
            code=f"HTTP_{exc.status_code}",
            message=str(exc.detail) if exc.detail else "Error HTTP en monitoreo.",
            correlation_id=correlation_id,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", CORRELATION_ID_CTX.get())
        log_event(
            logger,
            logging.ERROR,
            "monitoring_unhandled_exception",
            f"Excepcion no controlada: {type(exc).__name__}",
            method=request.method,
            path=request.url.path,
            status_code=500,
            result="error",
            correlation_id=correlation_id,
        )
        return build_error_response(
            status_code=500,
            code="INTERNAL_MONITORING_ERROR",
            message="Error interno en servicio de monitoreo.",
            correlation_id=correlation_id,
        )
