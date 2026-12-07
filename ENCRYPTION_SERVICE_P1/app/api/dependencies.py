"""Dependencias FastAPI de ENCRYPTION_SERVICE_P1."""

from __future__ import annotations

from fastapi import Request

from app.application.services.encryption_service import EncryptionApplicationService


async def get_encryption_service(request: Request) -> EncryptionApplicationService:
    """Obtiene el servicio criptografico desde el estado de FastAPI."""
    return request.app.state.encryption_service
