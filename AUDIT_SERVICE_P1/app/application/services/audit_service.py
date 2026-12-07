"""Servicio de aplicacion para ingesta append-only, consulta y verificacion HMAC."""

from __future__ import annotations

import threading

from app.application.commands.audit_commands import AppendAuditEventCommand
from app.application.queries.audit_queries import ListAuditEventsQuery
from app.domain.entities.audit_event import AuditEventEntity, IntegrityVerificationReport
from app.domain.repositories.audit_repository import AuditRepository
from app.security.audit_chain import AuditHashChain
from app.security.sanitizer import validate_no_sensitive_audit_content
from app.utils.metrics import metrics_registry


class AuditApplicationService:
    """Coordina validacion anti-secretos, enlace HMAC-SHA-256 y verificacion de integridad."""

    def __init__(self, *, repository: AuditRepository, chain: AuditHashChain) -> None:
        """Inicializa el servicio con repositorio y motor de cadena HMAC."""
        self._repo = repository
        self._chain = chain
        self._append_lock = threading.Lock()

    def health_check(self) -> bool:
        """Verifica disponibilidad del almacenamiento de auditoria."""
        return self._repo.health_check()

    def append_event(self, cmd: AppendAuditEventCommand) -> AuditEventEntity:
        """Valida politica anti-secretos, enlaza previous_hash y persiste el evento."""
        validate_no_sensitive_audit_content(
            metadata=cmd.metadata,
            action=cmd.action,
            resource_id=cmd.resource_id,
        )

        with self._append_lock:
            previous_hash = self._repo.get_latest_hash()
            event_hash = self._chain.compute_event_hash(
                event_id=cmd.event_id,
                timestamp_utc=cmd.timestamp_utc,
                service_name=cmd.service_name,
                service_instance_id=cmd.service_instance_id,
                actor_id=cmd.actor_id,
                actor_type=cmd.actor_type,
                action=cmd.action,
                resource_type=cmd.resource_type,
                resource_id=cmd.resource_id,
                source_ip=cmd.source_ip,
                result=cmd.result,
                correlation_id=cmd.correlation_id,
                previous_hash=previous_hash,
                metadata=cmd.metadata,
            )
            entity = AuditEventEntity(
                sequence_no=0,
                event_id=cmd.event_id,
                timestamp_utc=cmd.timestamp_utc,
                service_name=cmd.service_name,
                service_instance_id=cmd.service_instance_id,
                actor_id=cmd.actor_id,
                actor_type=cmd.actor_type,
                action=cmd.action,
                resource_type=cmd.resource_type,
                resource_id=cmd.resource_id,
                source_ip=cmd.source_ip,
                result=cmd.result,
                correlation_id=cmd.correlation_id,
                previous_hash=previous_hash,
                event_hash=event_hash,
                metadata=dict(cmd.metadata),
            )
            stored = self._repo.append_event(entity)

        metrics_registry.inc(
            "audit_events_total",
            {"result": cmd.result, "action": cmd.action},
        )
        return stored

    def list_events(self, query: ListAuditEventsQuery) -> list[AuditEventEntity]:
        """Consulta eventos de auditoria ordenados por secuencia."""
        return self._repo.list_events(
            service_name=query.service_name,
            actor_id=query.actor_id,
            action=query.action,
            resource_type=query.resource_type,
            result=query.result,
            correlation_id=query.correlation_id,
            limit=query.limit,
            offset=query.offset,
        )

    def verify_integrity(self) -> IntegrityVerificationReport:
        """Recorre todos los eventos paginados y verifica la cadena HMAC completa."""
        all_events: list[AuditEventEntity] = []
        offset = 0
        batch_size = 1000
        while True:
            batch = self._repo.list_events(limit=batch_size, offset=offset)
            if not batch:
                break
            all_events.extend(batch)
            if len(batch) < batch_size:
                break
            offset += batch_size

        report = self._chain.verify_chain(all_events)
        metrics_registry.inc("audit_integrity_checks_total", {"status": report.status})
        if not report.valid:
            metrics_registry.inc("audit_integrity_failures_total", {"reason": report.reason or "unknown"})
        return report
