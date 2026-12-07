"""Metricas Prometheus para AUTHENTICATION_SERVICE_P1."""

from __future__ import annotations

from prometheus_client import Counter, Histogram

AUTH_LOGIN_ATTEMPTS_TOTAL = Counter(
    "auth_login_attempts_total",
    "Total de intentos de autenticacion clasificados por resultado",
    labelnames=("result",),
)

AUTH_TOKEN_OPERATIONS_TOTAL = Counter(
    "auth_token_operations_total",
    "Operaciones sobre tokens de acceso y refresco",
    labelnames=("operation", "result"),
)

AUTH_HTTP_REQUESTS_TOTAL = Counter(
    "auth_http_requests_total",
    "Total de solicitudes HTTP procesadas por el servicio de autenticacion",
    labelnames=("method", "path", "status_code"),
)

AUTH_HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "auth_http_request_duration_seconds",
    "Latencia de solicitudes HTTP en segundos",
    labelnames=("method", "path"),
)
