"""Entidades de dominio para credenciales, sesiones y refresh tokens."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.domain.value_objects.role import Role


@dataclass(slots=True)
class UserCredentials:
    """Credenciales de usuario almacenadas via DATABASE_SERVICE_P1."""

    user_id: str
    username: str
    email: str
    display_name: str
    password_hash: str
    role: Role
    failed_attempts: int
    locked_until_utc: datetime | None
    is_enabled: bool
    is_active: bool
    password_changed_utc: datetime | None = None


@dataclass(slots=True)
class AuthSession:
    """Sesion de usuario asociada a una familia de refresh tokens."""

    session_id: str
    user_id: str
    token_family_id: str
    source_ip: str
    user_agent: str
    revoked: bool
    revoked_reason: str | None
    created_at_utc: datetime
    expires_at_utc: datetime
    last_activity_utc: datetime


@dataclass(slots=True)
class RefreshTokenRecord:
    """Registro de refresh token rotativo almacenado como hash SHA-256."""

    token_id: str
    session_id: str
    user_id: str
    token_family_id: str
    token_hash_sha256: str
    parent_token_id: str | None
    is_used: bool
    is_revoked: bool
    issued_at_utc: datetime
    expires_at_utc: datetime
    used_at_utc: datetime | None = None


@dataclass(slots=True)
class TokenPair:
    """Par de tokens emitido al autenticar o rotar."""

    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int
    session_id: str
    user_id: str
    role: Role
