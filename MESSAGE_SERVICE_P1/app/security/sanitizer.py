"""Validacion y sanitizacion de entradas de mensajeria."""

from __future__ import annotations

import re

from app.domain.exceptions import MessageSizeExceededError, ValidationDomainError

_SAFE_IDENTIFIER_REGEX = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_CONTROL_CHARS_REGEX = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def validate_identifier(value: str, field_name: str, max_length: int = 36) -> str:
    """Valida identificadores contra patrones seguros sin caracteres de control ni inyeccion."""
    cleaned = value.strip()
    if not cleaned or len(cleaned) > max_length or not _SAFE_IDENTIFIER_REGEX.match(cleaned):
        raise ValidationDomainError(
            message=f"El campo '{field_name}' tiene un formato invalido.",
            code="INVALID_IDENTIFIER",
            status_code=422,
            details=[{"field": field_name}],
        )
    return cleaned


def validate_and_sanitize_message_text(content: str, max_bytes: int) -> tuple[str, int]:
    """Limpia caracteres de control NUL/ASCII peligrosos y valida longitud en bytes UTF-8."""
    if not isinstance(content, str):
        raise ValidationDomainError(
            message="El contenido del mensaje debe ser texto UTF-8 valido.",
            code="INVALID_MESSAGE_CONTENT",
            status_code=422,
        )

    cleaned = _CONTROL_CHARS_REGEX.sub("", content)
    if not cleaned.strip():
        raise ValidationDomainError(
            message="El mensaje no puede estar vacio.",
            code="EMPTY_MESSAGE",
            status_code=422,
        )

    byte_length = len(cleaned.encode("utf-8"))
    if byte_length > max_bytes:
        raise MessageSizeExceededError(max_bytes=max_bytes, actual_bytes=byte_length)

    return cleaned, byte_length
