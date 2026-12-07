"""Jerarquia de excepciones del dominio de perfiles, contactos y bloqueos."""

from __future__ import annotations

from typing import Any


class UserDomainError(Exception):
    """Excepcion base del dominio de usuarios."""

    code: str = "USER_DOMAIN_ERROR"
    status_code: int = 400

    def __init__(
        self,
        message: str,
        code: str | None = None,
        status_code: int | None = None,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or []


class UserNotFoundError(UserDomainError):
    """Usuario o recurso relacionado no encontrado."""

    code = "USER_NOT_FOUND"
    status_code = 404


class UserAlreadyExistsError(UserDomainError):
    """Conflicto por username, email o user_id duplicado."""

    code = "USER_ALREADY_EXISTS"
    status_code = 409


class ForbiddenAccessError(UserDomainError):
    """Acceso denegado por reglas anti-IDOR o RBAC."""

    code = "FORBIDDEN_ACCESS"
    status_code = 403


class ProfileNotSearchableError(UserDomainError):
    """El perfil tiene privacy_searchable deshabilitado para terceros."""

    code = "PROFILE_NOT_SEARCHABLE"
    status_code = 403


class SelfOperationNotAllowedError(UserDomainError):
    """Operacion invalida sobre el mismo identificador de usuario."""

    code = "SELF_OPERATION_NOT_ALLOWED"
    status_code = 400


class UserBlockedError(UserDomainError):
    """Operacion impedida porque existe un bloqueo activo entre los usuarios."""

    code = "USER_BLOCKED"
    status_code = 403


class ContactAlreadyExistsError(UserDomainError):
    """El usuario ya existe en la lista de contactos."""

    code = "CONTACT_ALREADY_EXISTS"
    status_code = 409


class TokenInvalidError(UserDomainError):
    """Token Bearer JWT invalido, expirado o ausente."""

    code = "INVALID_OR_EXPIRED_TOKEN"
    status_code = 401


class UnauthorizedServiceError(UserDomainError):
    """Token de servicio interno ausente o invalido."""

    code = "UNAUTHORIZED_SERVICE"
    status_code = 401


class ExternalServiceUnavailableError(UserDomainError):
    """Servicio dependiente no disponible o circuito abierto."""

    code = "SERVICE_UNAVAILABLE"
    status_code = 503
