"""Dependencias FastAPI para AUDIT_SERVICE_P1."""

from __future__ import annotations

from fastapi import Request

from app.application.services.audit_service import AuditApplicationService


async def get_audit_service(request: Request) -> AuditApplicationService:
    """Obtiene el servicio de aplicacion de auditoria desde app.state."""
    return request.app.state.audit_service
