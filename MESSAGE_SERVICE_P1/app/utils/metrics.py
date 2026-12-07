"""Metricas Prometheus para MESSAGE_SERVICE_P1."""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge, Histogram, generate_latest

REGISTRY = CollectorRegistry(auto_describe=True)

MESSAGES_PROCESSED_TOTAL = Counter(
    "messages_processed_total",
    "Total de mensajes procesados por MESSAGE_SERVICE_P1",
    labelnames=("status", "transport"),
    registry=REGISTRY,
)

MESSAGES_REJECTED_TOTAL = Counter(
    "messages_rejected_total",
    "Total de mensajes rechazados por validacion, autorizacion o limite",
    labelnames=("reason", "transport"),
    registry=REGISTRY,
)

ACTIVE_WEBSOCKETS = Gauge(
    "active_websockets",
    "Numero de conexiones WebSocket activas en MESSAGE_SERVICE_P1",
    registry=REGISTRY,
)

HTTP_REQUESTS_TOTAL = Counter(
    "message_service_http_requests_total",
    "Total de peticiones HTTP recibidas por MESSAGE_SERVICE_P1",
    labelnames=("method", "path", "status_code"),
    registry=REGISTRY,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "message_service_http_request_duration_seconds",
    "Latencia de peticiones HTTP en segundos",
    labelnames=("method", "path"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    registry=REGISTRY,
)


def render_prometheus_metrics() -> tuple[bytes, str]:
    """Serializa las metricas en formato de texto Prometheus."""
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
