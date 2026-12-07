"""Jerarquia de excepciones del dominio de autenticacion."""

from __future__ import annotations

from typing import Any


class AuthDomainError(Exception):
    """Excepcion base del dominio de autenticacion."""

    code: str = "AUTH_DOMAIN_ERROR"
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


class InvalidCredentialsError(AuthDomainError):
    """Credenciales invalidas durante login o cambio de password."""

    code = "INVALID_CREDENTIALS"
    status_code = 401


class AccountLockedError(AuthDomainError):
    """Cuenta bloqueada temporalmente por intentos fallidos."""

    code = "ACCOUNT_LOCKED"
    status_code = 423


class UserDisabledError(AuthDomainError):
    """Usuario o credenciales deshabilitadas."""

    code = "ACCOUNT_DISABLED"
    status_code = 403


class UserAlreadyExistsError(AuthDomainError):
    """Conflicto por username o email ya registrado."""

    code = "USER_ALREADY_EXISTS"
    status_code = 409


class TokenExpiredOrInvalidError(AuthDomainError):
    """Token expirado, revocado o con firma invalida."""

    code = "INVALID_OR_EXPIRED_TOKEN"
    status_code = 401


class RefreshTokenReuseDetectedError(AuthDomainError):
    """Reuso detectado de un refresh token rotativo ya consumido."""

    code = "REFRESH_TOKEN_REUSE_DETECTED"
    status_code = 401


class RateLimitExceededError(AuthDomainError):
    """Limite de tasa excedido por ventana deslizante."""

    code = "RATE_LIMIT_EXCEEDED"
    status_code = 429


class UnauthorizedServiceError(AuthDomainError):
    """Token de servicio invalido o ausente para operaciones internas."""

    code = "UNAUTHORIZED_SERVICE"
    status_code = 401


class ExternalServiceUnavailableError(AuthDomainError):
    """Servicio dependiente no disponible o circuito abierto."""

    code = "SERVICE_UNAVAILABLE"
    status_code = 503
