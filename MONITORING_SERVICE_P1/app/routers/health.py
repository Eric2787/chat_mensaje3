"""Endpoints de salud y metricas de MONITORING_SERVICE_P1."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request, Response

router = APIRouter(tags=["observability"])


@router.get("/health/live")
async def health_live(request: Request) -> dict[str, Any]:
    """Liveness probe del servicio de monitoreo."""
    settings = request.app.state.settings
    return {
        "status": "alive",
        "service": settings.SERVICE_NAME,
        "timestamp_utc": datetime.now(UTC).isoformat(),
    }


@router.get("/health/ready")
async def health_ready(request: Request) -> Response:
    """Readiness probe del servicio de monitoreo."""
    settings = request.app.state.settings
    poller_task = getattr(request.app.state, "poller_task", None)
    poller_running = poller_task is not None and not poller_task.done()
    ready = getattr(request.app.state, "state_store", None) is not None
    payload = {
        "status": "ready" if ready else "not_ready",
        "service": settings.SERVICE_NAME,
        "checks": {
            "targets_configured": len(settings.SERVICE_TARGETS),
            "poller_running": poller_running,
        },
        "timestamp_utc": datetime.now(UTC).isoformat(),
    }
    return Response(
        content=json.dumps(payload, ensure_ascii=False),
        status_code=200 if ready else 503,
        media_type="application/json",
    )


@router.get("/metrics")
async def metrics_endpoint(request: Request) -> Response:
    """Expone metricas Prometheus del propio servicio de monitoreo."""
    rendered = request.app.state.metrics.render_prometheus()
    return Response(
        content=rendered,
        status_code=200,
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
