"""Utilidades de tiempo UTC normalizado ISO-8601."""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Retorna la fecha/hora actual con zona horaria UTC explicita."""
    return datetime.now(tz=UTC)


def format_utc_iso(value: datetime) -> str:
    """Formatea un datetime en ISO-8601 UTC acabado en 'Z'."""
    if value.tzinfo is None:
        normalized = value.replace(tzinfo=UTC)
    else:
        normalized = value.astimezone(UTC)
    return normalized.isoformat().replace("+00:00", "Z")


def parse_utc_iso(raw: str) -> datetime:
    """Parsea una cadena ISO-8601 asegurando zona horaria UTC."""
    normalized = raw.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
