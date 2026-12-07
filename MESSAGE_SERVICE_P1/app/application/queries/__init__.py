"""Consultas de lectura de la capa de aplicacion."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ListConversationsQuery:
    """Consulta de conversaciones activas para el usuario autenticado."""

    user_id: str
    limit: int
    offset: int
    correlation_id: str
