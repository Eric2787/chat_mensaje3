"""Validadores de identificadores y rangos temporales para consultas de historial."""

from __future__ import annotations

import re

from app.domain.exceptions import ValidationDomainError

_SAFE_IDENTIFIER_REGEX = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def validate_identifier(value: str, field_name: str, max_length: int = 36) -> str:
    """Valida identificadores evitando inyeccion y caracteres de control."""
    cleaned = value.strip()
    if not cleaned or len(cleaned) > max_length or not _SAFE_IDENTIFIER_REGEX.match(cleaned):
        raise ValidationDomainError(
            message=f"El campo '{field_name}' tiene un formato invalido.",
            code="INVALID_IDENTIFIER",
            status_code=422,
            details=[{"field": field_name}],
        )
    return cleaned
