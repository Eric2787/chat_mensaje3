"""Almacen en memoria append-only para pruebas sin DATABASE_SERVICE_P1."""

from __future__ import annotations

import threading

from app.domain.entities.audit_event import AuditEventEntity
from app.security.audit_chain import GENESIS_HASH


class InMemoryAuditStore:
    """Almacenamiento en memoria append-only thread-safe."""

    def __init__(self) -> None:
        """Inicializa la lista de eventos de auditoria."""
        self._lock = threading.RLock()
        self._events: list[AuditEventEntity] = []

    def get_latest_hash(self) -> str:
        """Retorna el ultimo EVENT_HASH o el hash genesis de 64 ceros."""
        with self._lock:
            if not self._events:
                return GENESIS_HASH
            return self._events[-1].event_hash

    def append(self, event: AuditEventEntity) -> AuditEventEntity:
        """Agrega un evento al final de la lista."""
        with self._lock:
            seq = len(self._events) + 1
            stored = AuditEventEntity(
                sequence_no=seq,
                event_id=event.event_id,
                timestamp_utc=event.timestamp_utc,
                service_name=event.service_name,
                service_instance_id=event.service_instance_id,
                actor_id=event.actor_id,
                actor_type=event.actor_type,
                action=event.action,
                resource_type=event.resource_type,
                resource_id=event.resource_id,
                source_ip=event.source_ip,
                result=event.result,
                correlation_id=event.correlation_id,
                previous_hash=event.previous_hash,
                event_hash=event.event_hash,
                metadata=dict(event.metadata),
            )
            self._events.append(stored)
            return stored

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
        """Consulta eventos filtrados en orden de secuencia."""
        with self._lock:
            filtered = [
                ev
                for ev in self._events
                if (not service_name or ev.service_name == service_name)
                and (not actor_id or ev.actor_id == actor_id)
                and (not action or ev.action == action)
                and (not resource_type or ev.resource_type == resource_type)
                and (not result or ev.result == result)
                and (not correlation_id or ev.correlation_id == correlation_id)
            ]
            return filtered[offset : offset + limit]

    def unsafe_replace_for_tamper_test(self, index: int, modified_event: AuditEventEntity) -> None:
        """Metodo exclusivo para simular manipulacion en pruebas de seguridad."""
        with self._lock:
            self._events[index] = modified_event
