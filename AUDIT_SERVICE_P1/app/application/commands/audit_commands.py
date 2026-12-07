"""Objetos comando para ingesta de eventos de auditoria."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class AppendAuditEventCommand:
    """Comando para encadenar y persistir un evento de auditoria."""

    event_id: str
    timestamp_utc: datetime
    service_name: str
    service_instance_id: str
    actor_id: str
    actor_type: str
    action: str
    resource_type: str
    resource_id: str
    source_ip: str
    result: str
    correlation_id: str
    metadata: dict[str, Any]
