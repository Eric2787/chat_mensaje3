"""Esquemas de solicitud y respuesta del API de autenticacion."""

from __future__ import annotations

import re

from pydantic import BaseModel, EmailStr, Field, field_validator

USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")


def validate_password_strength(password: str) -> str:
    """Valida politica minima de complejidad de contrasenas."""
    if len(password) < 12 or len(password) > 128:
        raise ValueError("La contrasena debe tener entre 12 y 128 caracteres.")
    has_upper = any(ch.isupper() for ch in password)
    has_lower = any(ch.islower() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    has_symbol = any(not ch.isalnum() for ch in password)
    if not (has_upper and has_lower and has_digit and has_symbol):
        raise ValueError(
            "La contrasena debe incluir mayuscula, minuscula, digito y caracter especial."
        )
    return password


class RegisterRequest(BaseModel):
    """Solicitud de registro de usuario."""

    username: str = Field(min_length=3, max_length=32)
    display_name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str) -> str:
        """Valida formato permitido de username."""
        cleaned = value.strip()
        if not USERNAME_PATTERN.match(cleaned):
            raise ValueError(
                "username solo permite caracteres alfanumericos, '_', '.' y '-' (3-32)."
            )
        return cleaned

    @field_validator("display_name")
    @classmethod
    def check_display_name(cls, value: str) -> str:
        """Normaliza display_name."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("display_name no puede estar vacio.")
        return cleaned

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        """Valida complejidad de la contrasena."""
        return validate_password_strength(value)


class RegisterResponse(BaseModel):
    """Respuesta al registrar un nuevo usuario."""

    user_id: str
    username: str
    role: str


class LoginRequest(BaseModel):
    """Credenciales de inicio de sesion."""

    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    """Par de tokens emitido tras autenticacion o refresco."""

    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int
    session_id: str
    user_id: str
    role: str


class RefreshRequest(BaseModel):
    """Solicitud de rotacion de refresh token."""

    refresh_token: str = Field(min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    """Solicitud opcional de cierre de sesion con refresh token."""

    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)


class LogoutAllResponse(BaseModel):
    """Respuesta de cierre global de sesiones."""

    revoked_sessions: int
    message: str


class ChangePasswordRequest(BaseModel):
    """Solicitud de cambio de contrasena para usuario autenticado."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_new_password(cls, value: str) -> str:
        """Valida complejidad de la nueva contrasena."""
        return validate_password_strength(value)


class MessageResponse(BaseModel):
    """Respuesta simple con mensaje operativo."""

    message: str


class IntrospectRequest(BaseModel):
    """Solicitud de introspeccion de access token RS256."""

    token: str = Field(min_length=16, max_length=4096)


class IntrospectResponse(BaseModel):
    """Respuesta estilo RFC 7662 de estado de token."""

    active: bool
    sub: str | None = None
    role: str | None = None
    sid: str | None = None
    jti: str | None = None
    iss: str | None = None
    aud: str | None = None
    exp: int | None = None
    iat: int | None = None
