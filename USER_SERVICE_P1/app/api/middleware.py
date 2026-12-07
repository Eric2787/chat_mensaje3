"""Middleware de trazabilidad, seguridad HTTP y logging JSON estructurado."""

from __future__ import annotations

import logging
import time
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.infrastructure.logging.logger import StructuredLogger
from app.utils.metrics import USER_HTTP_REQUEST_DURATION_SECONDS, USER_HTTP_REQUESTS_TOTAL


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Propaga correlation_id/request_id, cabeceras defensivas y logs de auditoria tecnica."""

    def __init__(self, app: object, *, logger: StructuredLogger) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._logger = logger

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        """Intercepta peticiones HTTP para observabilidad y cabeceras seguras."""
        start = time.perf_counter()
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid4())
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        source_ip = request.client.host if request.client else "unknown"

        request.state.correlation_id = correlation_id
        request.state.request_id = request_id
        request.state.source_ip = source_ip
        request.state.actor_id = "anonymous"

        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception:
            duration_ms = (time.perf_counter() - start) * 1000.0
            self._logger.log_event(
                level=logging.ERROR,
                event_name="http_request_unhandled_error",
                correlation_id=correlation_id,
                request_id=request_id,
                actor_id=getattr(request.state, "actor_id", "anonymous"),
                source_ip=source_ip,
                method=request.method,
                path=request.url.path,
                status_code=500,
                duration_ms=duration_ms,
                result="ERROR",
            )
            raise

        duration_s = time.perf_counter() - start
        duration_ms = duration_s * 1000.0
        USER_HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            path=request.url.path,
            status_code=str(status_code),
        ).inc()
        USER_HTTP_REQUEST_DURATION_SECONDS.labels(
            method=request.method,
            path=request.url.path,
        ).observe(duration_s)

        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"

        result_label = "SUCCESS" if status_code < 400 else "FAILURE"
        self._logger.log_event(
            level=logging.INFO if status_code < 500 else logging.ERROR,
            event_name="http_request_completed",
            correlation_id=correlation_id,
            request_id=request_id,
            actor_id=getattr(request.state, "actor_id", "anonymous"),
            source_ip=source_ip,
            method=request.method,
            path=request.url.path,
            status_code=status_code,
            duration_ms=duration_ms,
            result=result_label,
        )
        return response
