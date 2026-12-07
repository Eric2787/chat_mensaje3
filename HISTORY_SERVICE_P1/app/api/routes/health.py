"""Endpoints operativos de salud (/health/live, /health/ready) y /metrics."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import ServiceContainer, get_container
from app.utils.correlation import get_correlation_id
from app.utils.metrics import render_prometheus_metrics
from app.utils.time_utils import format_utc_iso, utc_now

router = APIRouter(tags=["Observability"])


@router.get("/health/live")
async def health_live(
    container: ServiceContainer = Depends(get_container),
) -> dict[str, str]:
    """Probe de liveness: confirma que el proceso ASGI esta activo."""
    return {
        "status": "alive",
        "service": container.settings.service_name,
        "version": container.settings.service_version,
        "timestamp_utc": format_utc_iso(utc_now()),
    }


@router.get("/health/ready")
async def health_ready(
    response: Response,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, object]:
    """Probe de readiness: verifica conectividad hacia DATABASE_SERVICE_P1 y ENCRYPTION_SERVICE_P1."""
    correlation_id = get_correlation_id()
    db_ok, enc_ok, audit_ok = await asyncio.gather(
        container.db_client.check_ready(correlation_id),
        container.encryption_client.check_ready(correlation_id),
        container.audit_client.check_ready(correlation_id),
    )

    core_ready = db_ok and enc_ok and (audit_ok or not container.settings.audit_fail_closed)
    if not core_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "ready" if core_ready else "degraded",
        "service": container.settings.service_name,
        "version": container.settings.service_version,
        "timestamp_utc": format_utc_iso(utc_now()),
        "dependencies": {
            "database_service": "up" if db_ok else "down",
            "encryption_service": "up" if enc_ok else "down",
            "audit_service": "up" if audit_ok else "down",
        },
    }


@router.get("/metrics")
async def prometheus_metrics() -> Response:
    """Expone metricas en formato Prometheus."""
    payload, content_type = render_prometheus_metrics()
    return Response(content=payload, media_type=content_type)
