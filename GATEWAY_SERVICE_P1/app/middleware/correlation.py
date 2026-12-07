"""Middleware de Correlation-ID, trazabilidad por peticion y metricas HTTP."""

from __future__ import annotations

import logging
import re
import time
import uuid

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.logging_config import (
    ACTOR_ID_CTX,
    CORRELATION_ID_CTX,
    REQUEST_ID_CTX,
    SOURCE_IP_CTX,
    log_event,
)
from app.metrics import GatewayMetricsRegistry

_SAFE_CID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def normalize_path_group(path: str) -> str:
    """Agrupa rutas dinamicas para evitar cardinalidad infinita en Prometheus."""
    segments = [seg for seg in path.split("/") if seg]
    if len(segments) >= 3 and segments[0] == "api" and segments[1] == "v1":
        return f"/api/v1/{segments[2]}"
    if path.startswith("/ws/"):
        return "/ws/chat"
    if path in {"/health/live", "/health/ready", "/metrics"}:
        return path
    return "/other"


def extract_client_ip(request: Request) -> str:
    """Obtiene la IP del cliente desde la conexion directa."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class CorrelationAndAuditMiddleware(BaseHTTPMiddleware):
    """Propaga X-Correlation-ID, registra logs JSON estructurados y mide latencia."""

    def __init__(
        self,
        app,  # type: ignore[no-untyped-def]
        *,
        logger: logging.Logger,
        metrics: GatewayMetricsRegistry,
    ) -> None:
        """Inicializa el middleware con el logger estructurado y registro de metricas."""
        super().__init__(app)
        self._logger = logger
        self._metrics = metrics

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Asigna IDs de trazabilidad, ejecuta la peticion y registra el resultado."""
        raw_cid = request.headers.get("X-Correlation-ID", "").strip()
        correlation_id = raw_cid if _SAFE_CID_PATTERN.match(raw_cid) else str(uuid.uuid4())
        request_id = str(uuid.uuid4())
        source_ip = extract_client_ip(request)

        cid_token = CORRELATION_ID_CTX.set(correlation_id)
        req_token = REQUEST_ID_CTX.set(request_id)
        actor_token = ACTOR_ID_CTX.set("anonymous")
        ip_token = SOURCE_IP_CTX.set(source_ip)

        request.state.correlation_id = correlation_id
        request.state.request_id = request_id
        request.state.source_ip = source_ip
        request.state.actor_id = "anonymous"

        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Correlation-ID"] = correlation_id
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            elapsed_seconds = time.perf_counter() - started
            duration_ms = elapsed_seconds * 1000.0
            actor_id = getattr(request.state, "actor_id", "anonymous")
            path_group = normalize_path_group(request.url.path)
            self._metrics.record_http_request(
                method=request.method,
                path_group=path_group,
                status_code=status_code,
                duration_seconds=elapsed_seconds,
            )
            result_label = "ok" if status_code < 400 else "error"
            log_level = logging.INFO if status_code < 500 else logging.ERROR
            log_event(
                self._logger,
                log_level,
                "gateway_http_request",
                f"{request.method} {request.url.path} -> {status_code}",
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                duration_ms=duration_ms,
                result=result_label,
                actor_id=actor_id,
                source_ip=source_ip,
                correlation_id=correlation_id,
                request_id=request_id,
            )
            CORRELATION_ID_CTX.reset(cid_token)
            REQUEST_ID_CTX.reset(req_token)
            ACTOR_ID_CTX.reset(actor_token)
            SOURCE_IP_CTX.reset(ip_token)
