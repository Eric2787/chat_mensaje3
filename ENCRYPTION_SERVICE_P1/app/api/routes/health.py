"""Endpoints de observabilidad (/health/live, /health/ready, /metrics)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from app.api.dependencies import get_encryption_service
from app.application.services.encryption_service import EncryptionApplicationService
from app.utils.metrics import metrics_registry

router = APIRouter(tags=["observability"])


@router.get("/health/live")
async def health_live() -> dict[str, str]:
    """Sonda de vida del microservicio."""
    return {"status": "alive", "service": "ENCRYPTION_SERVICE_P1", "version": "1.0.0"}


@router.get("/health/ready")
async def health_ready(
    service: EncryptionApplicationService = Depends(get_encryption_service),
) -> Response:
    """Sonda de disponibilidad verificando derivacion HKDF."""
    if not service.health_check():
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "service": "ENCRYPTION_SERVICE_P1"},
        )
    return JSONResponse(
        status_code=200,
        content={"status": "ready", "service": "ENCRYPTION_SERVICE_P1"},
    )


@router.get("/metrics")
async def metrics() -> PlainTextResponse:
    """Expone metricas Prometheus en formato text/plain."""
    return PlainTextResponse(
        content=metrics_registry.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
