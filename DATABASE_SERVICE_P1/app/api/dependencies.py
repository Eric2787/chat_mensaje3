"""Dependencias de inyeccion FastAPI para DATABASE_SERVICE_P1."""

from __future__ import annotations

from fastapi import Request

from app.application.services.database_service import DatabaseApplicationService


async def get_database_service(request: Request) -> DatabaseApplicationService:
    """Obtiene el servicio de aplicacion desde el estado de la app."""
    return request.app.state.database_service
