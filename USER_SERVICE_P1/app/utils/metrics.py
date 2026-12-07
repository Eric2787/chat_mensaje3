"""Metricas Prometheus para USER_SERVICE_P1."""

from __future__ import annotations

from prometheus_client import Counter, Histogram

USER_OPERATIONS_TOTAL = Counter(
    "user_operations_total",
    "Operaciones de negocio sobre perfiles, contactos y bloqueos",
    labelnames=("operation", "result"),
)

USER_HTTP_REQUESTS_TOTAL = Counter(
    "user_http_requests_total",
    "Total de solicitudes HTTP procesadas por USER_SERVICE_P1",
    labelnames=("method", "path", "status_code"),
)

USER_HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "user_http_request_duration_seconds",
    "Latencia de solicitudes HTTP en segundos",
    labelnames=("method", "path"),
)
