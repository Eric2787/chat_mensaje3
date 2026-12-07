"""Endpoints de estado global, servicios y alertas de MONITORING_SERVICE_P1."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

router = APIRouter(prefix="/api/v1/monitoring", tags=["monitoring"])


@router.get("/status")
async def get_monitoring_status(request: Request) -> dict[str, Any]:
    """Devuelve el estado global consolidado del ecosistema distribuido."""
    summary = await request.app.state.state_store.get_status_summary()
    return summary


@router.get("/services")
async def get_monitored_services(request: Request) -> dict[str, Any]:
    """Devuelve el estado detallado y metricas clave de cada servicio monitoreado."""
    services = await request.app.state.state_store.list_services()
    return {"services": services, "count": len(services)}


@router.get("/alerts")
async def get_monitoring_alerts(
    request: Request,
    include_resolved: bool = Query(default=False),
) -> dict[str, Any]:
    """Devuelve alertas activas y opcionalmente resueltas."""
    alerts = await request.app.state.state_store.list_alerts(
        include_resolved=include_resolved
    )
    return {"alerts": alerts, "count": len(alerts)}
