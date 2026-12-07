"""Esquemas de perfiles, busqueda, contactos y bloqueos (sin credenciales)."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")


class CreateUserRequest(BaseModel):
    """Solicitud de creacion de perfil de usuario (prohibe campos extra)."""

    model_config = ConfigDict(extra="forbid")

    user_id: str | None = Field(default=None, min_length=3, max_length=36)
    username: str = Field(min_length=3, max_length=32)
    display_name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    bio: str | None = Field(default=None, max_length=256)
    privacy_searchable: bool = True
    privacy_show_status: bool = True

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str) -> str:
        """Valida caracteres permitidos para username."""
        cleaned = value.strip()
        if not USERNAME_PATTERN.match(cleaned):
            raise ValueError(
                "username solo permite alfanumericos, '_', '.' y '-' (3-32)."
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


class UpdateMyProfileRequest(BaseModel):
    """Solicitud de actualizacion parcial del perfil propio."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    bio: str | None = Field(default=None, max_length=256)
    privacy_searchable: bool | None = None
    privacy_show_status: bool | None = None
    is_active: bool | None = None

    @field_validator("display_name")
    @classmethod
    def check_display_name(cls, value: str | None) -> str | None:
        """Evita display_name compuesto solo de espacios."""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("display_name no puede estar vacio.")
        return cleaned


class UpdateActivationRequest(BaseModel):
    """Solicitud para activar o desactivar una cuenta."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool


class UserProfileResponse(BaseModel):
    """Respuesta de perfil de usuario con visibilidad ajustada por privacidad."""

    user_id: str
    username: str
    display_name: str
    email: str | None = None
    bio: str | None = None
    is_active: bool | None = None
    privacy_searchable: bool
    privacy_show_status: bool
    created_at_utc: datetime
    updated_at_utc: datetime


class UserPublicSummaryResponse(BaseModel):
    """Resumen publico devuelto en busquedas de usuarios."""

    user_id: str
    username: str
    display_name: str
    bio: str | None = None
    is_active: bool | None = None


class UserSearchResponse(BaseModel):
    """Resultado paginado de busqueda de perfiles."""

    items: list[UserPublicSummaryResponse]
    count: int


class AddContactRequest(BaseModel):
    """Solicitud opcional de alias al agregar contacto."""

    model_config = ConfigDict(extra="forbid")

    alias_name: str | None = Field(default=None, max_length=80)


class ContactResponse(BaseModel):
    """Representacion de contacto del usuario autenticado."""

    owner_user_id: str
    contact_user_id: str
    alias_name: str | None = None
    contact_username: str | None = None
    contact_display_name: str | None = None
    created_at_utc: datetime


class ContactListResponse(BaseModel):
    """Listado de contactos del usuario autenticado."""

    items: list[ContactResponse]
    count: int


class BlockUserRequest(BaseModel):
    """Solicitud opcional de motivo al bloquear un usuario."""

    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=200)


class BlockResponse(BaseModel):
    """Registro de bloqueo entre usuarios."""

    blocker_user_id: str
    blocked_user_id: str
    reason: str | None = None
    created_at_utc: datetime


class MessageResponse(BaseModel):
    """Mensaje simple de confirmacion operativa."""

    message: str
