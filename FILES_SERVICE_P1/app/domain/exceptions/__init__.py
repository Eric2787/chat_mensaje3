"""Excepciones de dominio y transporte interno para FILES_SERVICE_P1."""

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


class ForbiddenFileAccessError(ServiceBaseError):
    """El usuario autenticado no tiene permiso sobre la conversacion o el archivo."""

    def __init__(
        self,
        message: str = "Acceso denegado al recurso de archivo solicitado.",
        code: str = "FORBIDDEN_FILE_ACCESS",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 403 anti-IDOR."""
        super().__init__(code=code, message=message, status_code=403, details=details)


class UserBlockedError(ServiceBaseError):
    """Operacion bloqueada debido a restriccion de bloqueo entre usuarios."""

    def __init__(
        self,
        message: str = "No es posible enviar archivos debido a un bloqueo activo.",
        code: str = "USER_BLOCKED",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 403 por bloqueo entre participantes."""
        super().__init__(code=code, message=message, status_code=403, details=details)


class ResourceNotFoundError(ServiceBaseError):
    """Recurso de archivo o conversacion no encontrado."""

    def __init__(
        self,
        message: str = "Recurso no encontrado.",
        code: str = "RESOURCE_NOT_FOUND",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 404."""
        super().__init__(code=code, message=message, status_code=404, details=details)


class ValidationDomainError(ServiceBaseError):
    """Error de validacion de reglas de dominio o formato de entrada."""

    def __init__(
        self,
        message: str,
        code: str = "DOMAIN_VALIDATION_ERROR",
        status_code: int = 422,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 400/422."""
        super().__init__(code=code, message=message, status_code=status_code, details=details)


class FileSizeExceededError(ServiceBaseError):
    """Tamano del archivo supera el limite configurado MAX_FILE_SIZE_BYTES."""

    def __init__(self, max_bytes: int, actual_bytes: int) -> None:
        """Inicializa error HTTP 413 con tamano permitido y recibido."""
        super().__init__(
            code="FILE_SIZE_EXCEEDED",
            message=f"El archivo excede el limite maximo permitido de {max_bytes} bytes.",
            status_code=413,
            details=[{"max_bytes": max_bytes, "actual_bytes": actual_bytes}],
        )


class UnsupportedMediaTypeError(ServiceBaseError):
    """Tipo MIME, extension o firma binaria del archivo no permitida."""

    def __init__(
        self,
        message: str = "Tipo de archivo no permitido o firma binaria inconsistente.",
        code: str = "UNSUPPORTED_MEDIA_TYPE",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 415."""
        super().__init__(code=code, message=message, status_code=415, details=details)


class FileIntegrityError(ServiceBaseError):
    """Fallo de autenticidad criptografica o hash SHA-256 al descifrar archivo."""

    def __init__(
        self,
        message: str = "Fallo de integridad criptografica del archivo.",
        code: str = "FILE_INTEGRITY_ERROR",
    ) -> None:
        """Inicializa error HTTP 500 de integridad."""
        super().__init__(code=code, message=message, status_code=500)


class ConflictError(ServiceBaseError):
    """Conflicto de estado o clave duplicada."""

    def __init__(
        self,
        message: str,
        code: str = "CONFLICT",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa error HTTP 409."""
        super().__init__(code=code, message=message, status_code=409, details=details)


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
