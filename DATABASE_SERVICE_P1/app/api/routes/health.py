"""Endpoints de salud (/health/live, /health/ready) y metricas (/metrics)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from app.api.dependencies import get_database_service
from app.application.services.database_service import DatabaseApplicationService
from app.utils.metrics import metrics_registry

router = APIRouter(tags=["observability"])


@router.get("/health/live")
async def health_live() -> dict[str, str]:
    """Sonda de vida del proceso HTTP."""
    return {"status": "alive", "service": "DATABASE_SERVICE_P1", "version": "1.0.0"}


@router.get("/health/ready")
async def health_ready(
    service: DatabaseApplicationService = Depends(get_database_service),
) -> Response:
    """Sonda de disponibilidad verificando el backend de persistencia."""
    is_ready = service.health_check()
    if not is_ready:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "service": "DATABASE_SERVICE_P1"},
        )
    return JSONResponse(
        status_code=200,
        content={"status": "ready", "service": "DATABASE_SERVICE_P1"},
    )


@router.get("/metrics")
async def metrics() -> PlainTextResponse:
    """Expone metricas en formato Prometheus text/plain."""
    return PlainTextResponse(
        content=metrics_registry.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
