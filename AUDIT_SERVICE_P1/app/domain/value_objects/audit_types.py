"""Enumeraciones de dominio para eventos de auditoria."""

from __future__ import annotations

from enum import StrEnum


class AuditResult(StrEnum):
    """Resultados validos en AUDIT_EVENTS."""

    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    DENIED = "DENIED"
    ERROR = "ERROR"


class ActorType(StrEnum):
    """Tipos de actor auditado."""

    USER = "USER"
    SERVICE = "SERVICE"
    ADMIN = "ADMIN"
    SYSTEM = "SYSTEM"
