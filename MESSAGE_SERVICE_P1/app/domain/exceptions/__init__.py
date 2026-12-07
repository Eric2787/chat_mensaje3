"""Excepciones de dominio y transporte interno para MESSAGE_SERVICE_P1."""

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
        """Inicializa la excepcion con codigo, mensaje HTTP y detalles seguros."""
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details if details is not None else []


class AuthenticationError(ServiceBaseError):
    """Error de autenticacion JWT o credenciales invalidas."""

    def __init__(
        self,
        message: str = "Credenciales de autenticacion invalidas o ausentes.",
        code: str = "UNAUTHORIZED",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 401."""
        super().__init__(code=code, message=message, status_code=401, details=details)


class ForbiddenConversationAccessError(ServiceBaseError):
    """El usuario autenticado no es participante activo de la conversacion."""

    def __init__(
        self,
        message: str = "Acceso denegado a la conversacion solicitada.",
        code: str = "FORBIDDEN_CONVERSATION_ACCESS",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 403 anti-IDOR."""
        super().__init__(code=code, message=message, status_code=403, details=details)


class UserBlockedError(ServiceBaseError):
    """Operacion bloqueada debido a restriccion de bloqueo entre usuarios."""

    def __init__(
        self,
        message: str = "No es posible enviar mensajes debido a un bloqueo activo.",
        code: str = "USER_BLOCKED",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 403 por bloqueo entre participantes."""
        super().__init__(code=code, message=message, status_code=403, details=details)


class ResourceNotFoundError(ServiceBaseError):
    """Recurso solicitado no encontrado."""

    def __init__(
        self,
        message: str = "Recurso no encontrado.",
        code: str = "RESOURCE_NOT_FOUND",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 404."""
        super().__init__(code=code, message=message, status_code=404, details=details)


class ValidationDomainError(ServiceBaseError):
    """Error de validacion de reglas de dominio."""

    def __init__(
        self,
        message: str,
        code: str = "DOMAIN_VALIDATION_ERROR",
        status_code: int = 400,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 400/422."""
        super().__init__(code=code, message=message, status_code=status_code, details=details)


class MessageSizeExceededError(ServiceBaseError):
    """Tamano del mensaje supera el limite configurado MAX_MESSAGE_SIZE_BYTES."""

    def __init__(
        self,
        max_bytes: int,
        actual_bytes: int,
    ) -> None:
        """Inicializa error HTTP 413 con tamano permitido y recibido."""
        super().__init__(
            code="MESSAGE_SIZE_EXCEEDED",
            message=f"El mensaje excede el limite maximo permitido de {max_bytes} bytes.",
            status_code=413,
            details=[{"max_bytes": max_bytes, "actual_bytes": actual_bytes}],
        )


class ConflictError(ServiceBaseError):
    """Conflicto de estado o duplicado incompatible."""

    def __init__(
        self,
        message: str,
        code: str = "CONFLICT",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 409."""
        super().__init__(code=code, message=message, status_code=409, details=details)


class RateLimitExceededError(ServiceBaseError):
    """Limite de conexiones o peticiones excedido."""

    def __init__(
        self,
        message: str = "Se excedio el limite operativo permitido.",
        code: str = "RATE_LIMIT_EXCEEDED",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 429."""
        super().__init__(code=code, message=message, status_code=429, details=details)


class UpstreamServiceUnavailableError(ServiceBaseError):
    """Servicio interno dependiente no disponible o circuito abierto."""

    def __init__(
        self,
        service_name: str,
        message: str = "Servicio dependiente temporalmente no disponible.",
        code: str = "UPSTREAM_UNAVAILABLE",
        status_code: int = 503,
    ) -> None:
        """Inicializa error HTTP 502/503/504 para fallos de dependencias."""
        super().__init__(
            code=code,
            message=message,
            status_code=status_code,
            details=[{"dependency": service_name}],
        )
