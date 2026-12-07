"""Endpoints operativos de salud (/health/live, /health/ready) y /metrics."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import ServiceContainer, get_container
from app.utils.correlation import get_correlation_id
from app.utils.metrics import metrics_registry
from app.utils.time_utils import format_utc_iso, utc_now

router = APIRouter(tags=["Observability"])


async def _check_client_ready(client: object | None, correlation_id: str) -> bool:
    """Ejecuta check_ready en el cliente si esta configurado."""
    if client is None or not hasattr(client, "check_ready"):
        return True
    return bool(await client.check_ready(correlation_id))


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
    """Probe de readiness: verifica dependencias internas y almacenamiento local."""
    correlation_id = get_correlation_id()
    db_ok, enc_ok, audit_ok, storage_ok = await asyncio.gather(
        _check_client_ready(container.db_client, correlation_id),
        _check_client_ready(container.encryption_client, correlation_id),
        _check_client_ready(container.audit_client, correlation_id),
        container.blob_storage.health_check(),
    )

    core_ready = (
        db_ok
        and enc_ok
        and storage_ok
        and (audit_ok or not container.settings.audit_fail_closed)
    )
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
            "blob_storage": "up" if storage_ok else "down",
        },
    }


@router.get("/metrics")
async def prometheus_metrics() -> Response:
    """Expone metricas en formato Prometheus."""
    payload, content_type = metrics_registry.render_prometheus()
    return Response(content=payload, media_type=content_type)
