"""Comandos internos de auditoria y control en HISTORY_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RecordHistoryAuditCommand:
    """Comando para registrar acceso o denegacion al historial en AUDIT_SERVICE_P1."""

    actor_id: str
    action: str
    resource_type: str
    resource_id: str
    source_ip: str
    result: str
    correlation_id: str
