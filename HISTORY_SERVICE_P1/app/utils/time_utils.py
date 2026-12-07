"""Utilidades de tiempo UTC normalizado ISO-8601."""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Retorna fecha/hora actual en UTC."""
    return datetime.now(tz=UTC)


def format_utc_iso(value: datetime) -> str:
    """Formatea un datetime como cadena ISO-8601 UTC con sufijo Z."""
    if value.tzinfo is None:
        normalized = value.replace(tzinfo=UTC)
    else:
        normalized = value.astimezone(UTC)
    return normalized.isoformat().replace("+00:00", "Z")


def parse_utc_iso(raw: str) -> datetime:
    """Parsea una cadena ISO-8601 normalizandola a UTC."""
    normalized = raw.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
