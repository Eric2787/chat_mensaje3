"""Excepciones de dominio y transporte interno para HISTORY_SERVICE_P1."""

from __future__ import annotations

from typing import Any


class ServiceBaseError(Exception):
    """Excepcion base normalizada para errores de dominio, aplicacion e infraestructura."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa la excepcion con codigo, estado HTTP y detalles."""
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details if details is not None else []


class AuthenticationError(ServiceBaseError):
    """Error de autenticacion JWT."""

    def __init__(
        self,
        message: str = "Credenciales de autenticacion invalidas o ausentes.",
        code: str = "UNAUTHORIZED",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 401."""
        super().__init__(code=code, message=message, status_code=401, details=details)


class ForbiddenConversationAccessError(ServiceBaseError):
    """Acceso denegado por verificacion anti-IDOR de pertenencia a la conversacion."""

    def __init__(
        self,
        message: str = "Acceso denegado: el usuario no es participante activo de la conversacion.",
        code: str = "FORBIDDEN_CONVERSATION_ACCESS",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 403 anti-IDOR."""
        super().__init__(code=code, message=message, status_code=403, details=details)


class ResourceNotFoundError(ServiceBaseError):
    """Conversacion o recurso no encontrado."""

    def __init__(
        self,
        message: str = "Recurso solicitado no encontrado.",
        code: str = "RESOURCE_NOT_FOUND",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 404."""
        super().__init__(code=code, message=message, status_code=404, details=details)


class InvalidCursorError(ServiceBaseError):
    """Cursor de paginacion malformado, expirado o manipulado."""

    def __init__(
        self,
        message: str = "El cursor de paginacion es invalido o fue alterado.",
        code: str = "INVALID_CURSOR",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 400."""
        super().__init__(code=code, message=message, status_code=400, details=details)


class ValidationDomainError(ServiceBaseError):
    """Error de validacion de rangos temporales o identificadores."""

    def __init__(
        self,
        message: str,
        code: str = "DOMAIN_VALIDATION_ERROR",
        status_code: int = 400,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 400/422."""
        super().__init__(code=code, message=message, status_code=status_code, details=details)


class UpstreamServiceUnavailableError(ServiceBaseError):
    """Error o circuito abierto en servicio dependiente."""

    def __init__(
        self,
        service_name: str,
        message: str = "Servicio dependiente temporalmente no disponible.",
        code: str = "UPSTREAM_UNAVAILABLE",
        status_code: int = 503,
    ) -> None:
        """Inicializa error HTTP 502/503."""
        super().__init__(
            code=code,
            message=message,
            status_code=status_code,
            details=[{"dependency": service_name}],
        )
