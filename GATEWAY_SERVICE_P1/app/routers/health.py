"""Endpoints de salud (/health/live, /health/ready) y metricas (/metrics)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request, Response

router = APIRouter(tags=["observability"])


@router.get("/health/live")
async def health_live(request: Request) -> dict[str, Any]:
    """Liveness probe: confirma que el proceso HTTP del Gateway esta activo."""
    settings = request.app.state.settings
    return {
        "status": "alive",
        "service": settings.SERVICE_NAME,
        "timestamp_utc": datetime.now(UTC).isoformat(),
    }


@router.get("/health/ready")
async def health_ready(request: Request) -> Response:
    """Readiness probe: verifica clave publica JWT, secreto interno y circuit breakers."""
    import json

    settings = request.app.state.settings
    breakers = request.app.state.circuit_breakers
    breaker_states = await breakers.snapshot()
    open_breakers = [name for name, state in breaker_states.items() if state == "OPEN"]

    jwt_ready = getattr(request.app.state, "jwt_validator", None) is not None
    proxy_ready = getattr(request.app.state, "backend_proxy", None) is not None
    ready = jwt_ready and proxy_ready

    payload = {
        "status": "ready" if ready else "not_ready",
        "service": settings.SERVICE_NAME,
        "checks": {
            "jwt_public_key_loaded": jwt_ready,
            "backend_proxy_ready": proxy_ready,
            "circuit_breakers": breaker_states,
            "degraded_backends": open_breakers,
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
    """Expone metricas Prometheus del API Gateway."""
    rendered = request.app.state.metrics.render_prometheus()
    return Response(
        content=rendered,
        status_code=200,
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
