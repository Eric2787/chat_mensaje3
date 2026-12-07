"""Excepciones del dominio de autenticacion."""

from app.domain.exceptions.auth_exceptions import (
    AccountLockedError,
    AuthDomainError,
    ExternalServiceUnavailableError,
    InvalidCredentialsError,
    RateLimitExceededError,
    RefreshTokenReuseDetectedError,
    TokenExpiredOrInvalidError,
    UnauthorizedServiceError,
    UserAlreadyExistsError,
    UserDisabledError,
)

__all__ = [
    "AccountLockedError",
    "AuthDomainError",
    "ExternalServiceUnavailableError",
    "InvalidCredentialsError",
    "RateLimitExceededError",
    "RefreshTokenReuseDetectedError",
    "TokenExpiredOrInvalidError",
    "UnauthorizedServiceError",
    "UserAlreadyExistsError",
    "UserDisabledError",
]
