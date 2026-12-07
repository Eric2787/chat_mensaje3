"""Esquemas Pydantic de entrada y salida para AUTHENTICATION_SERVICE_P1."""

from app.schemas.auth_schemas import (
    ChangePasswordRequest,
    IntrospectRequest,
    IntrospectResponse,
    LoginRequest,
    LogoutAllResponse,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
)

__all__ = [
    "ChangePasswordRequest",
    "IntrospectRequest",
    "IntrospectResponse",
    "LoginRequest",
    "LogoutAllResponse",
    "LogoutRequest",
    "MessageResponse",
    "RefreshRequest",
    "RegisterRequest",
    "RegisterResponse",
    "TokenResponse",
]
