"""Objetos comando para casos de uso de autenticacion."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RegisterCommand:
    """Comando para registrar un nuevo usuario y sus credenciales."""

    username: str
    display_name: str
    email: str
    password: str
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class LoginCommand:
    """Comando para autenticar usuario y emitir sesion y tokens."""

    username: str
    password: str
    source_ip: str
    user_agent: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class RefreshTokenCommand:
    """Comando para rotar refresh token y emitir nuevo par de tokens."""

    refresh_token: str
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class LogoutCommand:
    """Comando para revocar la sesion activa del usuario."""

    user_id: str
    session_id: str
    refresh_token: str | None
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class LogoutAllCommand:
    """Comando para revocar todas las sesiones del usuario."""

    user_id: str
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class ChangePasswordCommand:
    """Comando para cambiar contrasena verificando la actual."""

    user_id: str
    current_password: str
    new_password: str
    source_ip: str
    correlation_id: str
