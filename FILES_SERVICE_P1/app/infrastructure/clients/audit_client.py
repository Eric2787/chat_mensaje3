"""Cliente HTTP hacia AUDIT_SERVICE_P1."""

from __future__ import annotations

import logging
import socket
from typing import Any

from app.domain.exceptions import ServiceBaseError
from app.domain.repositories import AuditGateway
from app.infrastructure.clients.base_http import BaseInternalHttpClient
from app.infrastructure.logging.logger import log_structured_event
from settings import Settings


class AuditServiceClient(BaseInternalHttpClient, AuditGateway):
    """Registra eventos de auditoria append-only en AUDIT_SERVICE_P1."""

    def __init__(
        self,
        settings: Settings,
        transport: Any | None = None,
    ) -> None:
        """Inicializa cliente contra AUDIT_SERVICE_URL."""
        import httpx

        super().__init__(
            service_name="AUDIT_SERVICE_P1",
            base_url=str(settings.audit_service_url),
            settings=settings,
            transport=transport,
            timeout=httpx.Timeout(connect=1.0, read=1.5, write=1.5, pool=1.5),
        )
        self._service_instance_id = f"{socket.gethostname()}-{settings.service_name.lower()}"
        self._fail_closed = settings.audit_fail_closed

    async def record_event(
        self,
        *,
        actor_id: str,
        actor_type: str,
        action: str,
        resource_type: str,
        resource_id: str,
        source_ip: str,
        result: str,
        correlation_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Envia un evento de auditoria sin incluir nunca DEKs ni contenido de archivos."""
        payload = {
            "service_name": self._source_service_name,
            "service_instance_id": self._service_instance_id,
            "actor_id": actor_id,
            "actor_type": actor_type,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "source_ip": source_ip,
            "result": result,
            "correlation_id": correlation_id,
            "metadata": metadata or {},
        }
        try:
            await self.request_json(
                "POST",
                "/api/v1/audit/events",
                json_body=payload,
                correlation_id=correlation_id,
                max_retries=0,
            )
        except ServiceBaseError as exc:
            log_structured_event(
                level=logging.ERROR,
                event_name="audit_dispatch_failed",
                result="ERROR",
                actor_id=actor_id,
                correlation_id=correlation_id,
                source_ip=source_ip,
                details={"action": action, "error_code": exc.code},
            )
            if self._fail_closed:
                raise
