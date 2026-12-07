"""Excepciones de dominio mapeadas a codigos HTTP normalizados."""

from __future__ import annotations

from typing import Any


class DatabaseDomainError(Exception):
    """Excepcion base de dominio para DATABASE_SERVICE_P1."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa la excepcion con codigo, mensaje y estado HTTP."""
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []


class ResourceNotFoundError(DatabaseDomainError):
    """Recurso no encontrado en el almacenamiento."""

    def __init__(self, resource: str, identifier: str) -> None:
        """Inicializa error 404 para recurso ausente."""
        super().__init__(
            code="RESOURCE_NOT_FOUND",
            message=f"{resource} '{identifier}' no encontrado.",
            status_code=404,
            details=[{"resource": resource, "identifier": identifier}],
        )


class DuplicateResourceError(DatabaseDomainError):
    """Violacion de unicidad en almacenamiento."""

    def __init__(self, resource: str, conflict_field: str) -> None:
        """Inicializa error 409 por duplicado."""
        super().__init__(
            code="DUPLICATE_RESOURCE",
            message=f"{resource} duplicado para campo '{conflict_field}'.",
            status_code=409,
            details=[{"resource": resource, "field": conflict_field}],
        )


class DomainConstraintError(DatabaseDomainError):
    """Violacion de regla de integridad o restriccion de dominio."""

    def __init__(self, message: str, field: str | None = None) -> None:
        """Inicializa error 422 por regla de dominio."""
        details = [{"field": field}] if field else []
        super().__init__(
            code="DOMAIN_CONSTRAINT_VIOLATION",
            message=message,
            status_code=422,
            details=details,
        )


class StorageBackendError(DatabaseDomainError):
    """Error operativo en el backend de base de datos."""

    def __init__(self, message: str) -> None:
        """Inicializa error 503 por indisponibilidad o falla de BD."""
        super().__init__(
            code="DATABASE_BACKEND_ERROR",
            message=message,
            status_code=503,
            details=[],
        )
