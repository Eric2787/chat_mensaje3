"""Excepciones del dominio de usuarios."""

from app.domain.exceptions.user_exceptions import (
    ContactAlreadyExistsError,
    ExternalServiceUnavailableError,
    ForbiddenAccessError,
    ProfileNotSearchableError,
    SelfOperationNotAllowedError,
    TokenInvalidError,
    UnauthorizedServiceError,
    UserAlreadyExistsError,
    UserBlockedError,
    UserDomainError,
    UserNotFoundError,
)

__all__ = [
    "ContactAlreadyExistsError",
    "ExternalServiceUnavailableError",
    "ForbiddenAccessError",
    "ProfileNotSearchableError",
    "SelfOperationNotAllowedError",
    "TokenInvalidError",
    "UnauthorizedServiceError",
    "UserAlreadyExistsError",
    "UserBlockedError",
    "UserDomainError",
    "UserNotFoundError",
]
