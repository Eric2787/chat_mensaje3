"""Cliente de auditoria hacia AUDIT_SERVICE_P1."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.infrastructure.clients.circuit_breaker import CircuitBreaker
from app.infrastructure.clients.database_client import build_httpx_tls_kwargs
from app.infrastructure.logging.logger import StructuredLogger, mask_sensitive_data


@dataclass(frozen=True, slots=True)
class AuditEventPayload:
    """Evento estructurado compatible con AUDIT_EVENTS de Oracle 19c."""

    actor_id: str
    actor_type: str
    action: str
    resource_type: str
    resource_id: str
    source_ip: str
    result: str
    correlation_id: str
    metadata: dict[str, Any] = field(default_factory=dict)


class AuditServiceClient(ABC):
    """Puerto abstracto para emision de eventos hacia AUDIT_SERVICE_P1."""

    @abstractmethod
    async def emit_event(self, event: AuditEventPayload) -> bool:
        """Envia un evento de auditoria y retorna True si fue aceptado."""
        raise NotImplementedError("Subclasses must implement emit_event.")

    @abstractmethod
    async def health_check(self, *, correlation_id: str) -> bool:
        """Verifica disponibilidad de AUDIT_SERVICE_P1."""
        raise NotImplementedError("Subclasses must implement health_check.")


class AuditHttpClient(AuditServiceClient):
    """Implementacion HTTPX hacia AUDIT_SERVICE_P1 con circuit breaker."""

    def __init__(
        self,
        *,
        base_url: str,
        service_name: str,
        service_instance_id: str,
        service_token: str,
        logger: StructuredLogger,
        timeout_seconds: float = 3.0,
        ca_cert_path: str | None = None,
        client_cert_path: str | None = None,
        client_key_path: str | None = None,
        circuit_breaker: CircuitBreaker | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._service_name = service_name
        self._service_instance_id = service_instance_id
        self._service_token = service_token
        self._logger = logger
        self._circuit_breaker = circuit_breaker or CircuitBreaker(name="AUDIT_SERVICE_P1")
        self._owns_client = client is None
        tls_kwargs = build_httpx_tls_kwargs(
            ca_cert_path=ca_cert_path,
            client_cert_path=client_cert_path,
            client_key_path=client_key_path,
        )
        audit_timeout = httpx.Timeout(
            connect=min(timeout_seconds, 1.0),
            read=min(timeout_seconds, 1.5),
            write=min(timeout_seconds, 1.5),
            pool=min(timeout_seconds, 1.0),
        )
        self._client = client or httpx.AsyncClient(
            base_url=self._base_url,
            timeout=audit_timeout,
            **tls_kwargs,
        )

    async def close(self) -> None:
        """Cierra la sesion HTTPX si pertenece a esta instancia."""
        if self._owns_client:
            await self._client.aclose()

    async def emit_event(self, event: AuditEventPayload) -> bool:
        """Emite el evento de auditoria sin interrumpir el flujo si auditoria degrada."""
        try:
            await self._circuit_breaker.before_call()
            body = {
                "service_name": self._service_name,
                "service_instance_id": self._service_instance_id,
                "actor_id": event.actor_id,
                "actor_type": event.actor_type,
                "action": event.action,
                "resource_type": event.resource_type,
                "resource_id": event.resource_id,
                "source_ip": event.source_ip,
                "result": event.result,
                "correlation_id": event.correlation_id,
                "metadata": mask_sensitive_data(event.metadata),
            }
            audit_headers = {
                "X-Source-Service": self._service_name,
                "X-Correlation-ID": event.correlation_id,
                "Accept": "application/json",
            }
            if self._service_token:
                audit_headers["X-Service-Token"] = self._service_token
            response = await self._client.post(
                "/api/v1/audit/events",
                headers=audit_headers,
                json=body,
            )
            if response.status_code < 400:
                await self._circuit_breaker.record_success()
                return True
            await self._circuit_breaker.record_failure()
            self._logger.log_event(
                level=logging.WARNING,
                event_name="audit_emission_rejected",
                correlation_id=event.correlation_id,
                actor_id=event.actor_id,
                source_ip=event.source_ip,
                method="POST",
                path="/api/v1/audit/events",
                status_code=response.status_code,
                result="FAILURE",
                details={"action": event.action},
            )
            return False
        except Exception as exc:
            await self._circuit_breaker.record_failure()
            self._logger.log_event(
                level=logging.WARNING,
                event_name="audit_emission_failed",
                correlation_id=event.correlation_id,
                actor_id=event.actor_id,
                source_ip=event.source_ip,
                method="POST",
                path="/api/v1/audit/events",
                status_code=503,
                result="ERROR",
                details={"action": event.action, "error": str(exc)},
            )
            return False

    async def health_check(self, *, correlation_id: str) -> bool:
        """Consulta el endpoint de readiness de AUDIT_SERVICE_P1."""
        try:
            response = await self._client.get(
                "/health/ready",
                headers={"X-Correlation-ID": correlation_id},
            )
            return response.status_code == 200
        except httpx.HTTPError:
            return False
