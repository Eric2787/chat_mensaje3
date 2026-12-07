"""Consultas de lectura de metadatos de claves."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ListKeyMetadataQuery:
    """Consulta para listar metadatos no secretos de versiones de clave."""

    include_retired: bool = True
