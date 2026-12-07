"""Funciones auxiliares de fecha y hora en UTC."""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Retorna la marca de tiempo actual consciente de zona horaria UTC."""
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """Normaliza un objeto datetime a UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def parse_iso_utc(value: str | datetime | None) -> datetime | None:
    """Convierte una cadena ISO-8601 o datetime a UTC."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return ensure_utc(value)
    normalized = value.replace("Z", "+00:00")
    return ensure_utc(datetime.fromisoformat(normalized))
