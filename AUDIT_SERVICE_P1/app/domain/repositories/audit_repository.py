"""Puerto de persistencia append-only para AUDIT_SERVICE_P1."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain.entities.audit_event import AuditEventEntity


class AuditRepository(ABC):
    """Contrato append-only para almacenamiento y lectura de eventos de auditoria."""

    @abstractmethod
    def health_check(self) -> bool:
        """Verifica disponibilidad del almacenamiento de auditoria."""
        raise NotImplementedError("health_check debe implementarse.")

    @abstractmethod
    def get_latest_hash(self) -> str:
        """Retorna el ultimo EVENT_HASH o el hash genesis de 64 ceros."""
        raise NotImplementedError("get_latest_hash debe implementarse.")

    @abstractmethod
    def append_event(self, event: AuditEventEntity) -> AuditEventEntity:
        """Inserta un nuevo evento en modo estrictamente append-only."""
        raise NotImplementedError("append_event debe implementarse.")

    @abstractmethod
    def list_events(
        self,
        *,
        service_name: str | None = None,
        actor_id: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        result: str | None = None,
        correlation_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditEventEntity]:
        """Consulta eventos ordenados cronologicamente por SEQUENCE_NO."""
        raise NotImplementedError("list_events debe implementarse.")
