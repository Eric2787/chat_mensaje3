"""Objetos consulta para perfiles, busqueda y contactos."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.value_objects.role import Role


@dataclass(frozen=True, slots=True)
class GetMyProfileQuery:
    """Consulta del perfil propio."""

    user_id: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class GetUserProfileQuery:
    """Consulta del perfil de otro usuario sujeta a privacidad y bloqueos."""

    requester_id: str
    requester_role: Role
    target_user_id: str
    source_ip: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class SearchUsersQuery:
    """Consulta de busqueda de usuarios buscables."""

    requester_id: str
    query: str
    limit: int
    offset: int
    correlation_id: str


@dataclass(frozen=True, slots=True)
class ListContactsQuery:
    """Consulta de contactos propios."""

    owner_user_id: str
    correlation_id: str
