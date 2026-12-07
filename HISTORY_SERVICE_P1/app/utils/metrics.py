"""Metricas Prometheus para HISTORY_SERVICE_P1."""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest

REGISTRY = CollectorRegistry(auto_describe=True)

HISTORY_QUERIES_TOTAL = Counter(
    "history_queries_total",
    "Total de consultas de historial procesadas",
    labelnames=("endpoint", "result"),
    registry=REGISTRY,
)

HISTORY_MESSAGES_DECRYPTED_TOTAL = Counter(
    "history_messages_decrypted_total",
    "Total de mensajes autorizados descifrados en consultas de historial",
    registry=REGISTRY,
)

HISTORY_ACCESS_DENIED_TOTAL = Counter(
    "history_access_denied_total",
    "Total de intentos denegados por politica anti-IDOR",
    registry=REGISTRY,
)

HTTP_REQUESTS_TOTAL = Counter(
    "history_service_http_requests_total",
    "Total de peticiones HTTP recibidas por HISTORY_SERVICE_P1",
    labelnames=("method", "path", "status_code"),
    registry=REGISTRY,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "history_service_http_request_duration_seconds",
    "Latencia de peticiones HTTP en segundos",
    labelnames=("method", "path"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    registry=REGISTRY,
)


def render_prometheus_metrics() -> tuple[bytes, str]:
    """Serializa las metricas en formato de texto Prometheus."""
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
