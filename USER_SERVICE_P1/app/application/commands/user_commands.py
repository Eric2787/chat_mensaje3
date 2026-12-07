"""Objetos comando para casos de uso de perfiles, contactos y bloqueos."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.value_objects.role import Role


@dataclass(frozen=True, slots=True)
class CreateUserCommand:
    """Comando para crear un perfil de usuario."""

    actor_id: str
    actor_role: Role | None
    is_internal_service: bool
    user_id: str | None
    username: str
    display_name: str
    email: str
    bio: str | None
    privacy_searchable: bool
    privacy_show_status: bool
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class UpdateMyProfileCommand:
    """Comando para actualizar el perfil propio del usuario autenticado."""

    user_id: str
    display_name: str | None
    bio: str | None
    privacy_searchable: bool | None
    privacy_show_status: bool | None
    is_active: bool | None
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class UpdateUserActivationCommand:
    """Comando para activar o desactivar una cuenta (ADMIN para otros, self para propia)."""

    actor_id: str
    actor_role: Role
    target_user_id: str
    is_active: bool
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class AddContactCommand:
    """Comando para agregar un contacto al propietario autenticado."""

    owner_user_id: str
    contact_user_id: str
    alias_name: str | None
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class RemoveContactCommand:
    """Comando para eliminar un contacto del propietario autenticado."""

    owner_user_id: str
    contact_user_id: str
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class BlockUserCommand:
    """Comando para bloquear a otro usuario."""

    blocker_user_id: str
    blocked_user_id: str
    reason: str | None
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class UnblockUserCommand:
    """Comando para desbloquear a otro usuario."""

    blocker_user_id: str
    blocked_user_id: str
    source_ip: str
    correlation_id: str
