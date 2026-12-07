"""Excepciones de dominio normalizadas para AUDIT_SERVICE_P1."""

from __future__ import annotations

from typing import Any


class AuditDomainError(Exception):
    """Excepcion base de dominio para AUDIT_SERVICE_P1."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa excepcion con codigo HTTP normalizado."""
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []


class SensitiveAuditDataError(AuditDomainError):
    """Rechazo de evento de auditoria por contener datos sensibles prohibidos."""

    def __init__(self, reason: str, offending_keys: list[str] | None = None) -> None:
        """Inicializa error 422 AUDIT_SENSITIVE_DATA_REJECTED."""
        details = [{"field": key} for key in (offending_keys or [])]
        super().__init__(
            code="AUDIT_SENSITIVE_DATA_REJECTED",
            message=reason,
            status_code=422,
            details=details,
        )


class AuditStorageUnavailableError(AuditDomainError):
    """Indisponibilidad del almacenamiento de auditoria."""

    def __init__(self, message: str) -> None:
        """Inicializa error 503 por fallo en backend de persistencia."""
        super().__init__(
            code="AUDIT_STORAGE_UNAVAILABLE",
            message=message,
            status_code=503,
            details=[],
        )
