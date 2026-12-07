"""Endpoints de observabilidad: /health/live, /health/ready y /metrics."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.api.dependencies import get_app_settings, get_user_repository
from app.domain.repositories.user_repository import UserRepository
from settings import Settings

router = APIRouter(tags=["Health & Metrics"])


@router.get("/health/live", status_code=status.HTTP_200_OK)
async def liveness(settings: Settings = Depends(get_app_settings)) -> dict[str, str]:
    """Confirma que el proceso de USER_SERVICE_P1 responde."""
    return {"status": "alive", "service": settings.SERVICE_NAME}


@router.get("/health/ready")
async def readiness(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    repository: UserRepository = Depends(get_user_repository),
) -> dict[str, object]:
    """Valida conectividad con DATABASE_SERVICE_P1."""
    correlation_id = getattr(request.state, "correlation_id", "readiness-check")
    db_ok = await repository.health_check(correlation_id=correlation_id)
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "not_ready",
            "service": settings.SERVICE_NAME,
            "dependencies": {"database_service": "unavailable"},
        }
    return {
        "status": "ready",
        "service": settings.SERVICE_NAME,
        "dependencies": {"database_service": "healthy"},
    }


@router.get("/metrics")
async def metrics() -> Response:
    """Expone metricas Prometheus del servicio."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
