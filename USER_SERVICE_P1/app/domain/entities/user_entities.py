"""Entidades de perfil de usuario, contactos y bloqueos sin credenciales."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class UserProfile:
    """Perfil de usuario alineado con CHAT_USERS en Oracle 19c (sin secretos)."""

    user_id: str
    username: str
    display_name: str
    email: str
    bio: str | None
    is_active: bool
    privacy_searchable: bool
    privacy_show_status: bool
    created_at_utc: datetime
    updated_at_utc: datetime


@dataclass(slots=True)
class UserContact:
    """Relacion de contacto unidireccional propiedad de owner_user_id."""

    owner_user_id: str
    contact_user_id: str
    alias_name: str | None
    created_at_utc: datetime
    contact_username: str | None = None
    contact_display_name: str | None = None


@dataclass(slots=True)
class UserBlock:
    """Registro de bloqueo entre usuarios."""

    blocker_user_id: str
    blocked_user_id: str
    reason: str | None
    created_at_utc: datetime
