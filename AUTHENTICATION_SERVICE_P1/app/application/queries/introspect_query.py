"""Consulta para introspeccion de access tokens."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class IntrospectTokenQuery:
    """Consulta para validar vigencia y estado de sesion de un JWT."""

    token: str
    source_ip: str
    correlation_id: str
