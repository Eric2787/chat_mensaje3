"""Funciones auxiliares de fecha y hora UTC."""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Retorna la fecha y hora actual en UTC."""
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """Normaliza un datetime a zona horaria UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def parse_iso_utc(value: str | datetime) -> datetime:
    """Convierte cadena ISO-8601 o datetime a UTC."""
    if isinstance(value, datetime):
        return ensure_utc(value)
    return ensure_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
