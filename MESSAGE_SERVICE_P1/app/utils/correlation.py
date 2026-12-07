"""Gestion de contexto de trazabilidad distribuida por solicitud."""

from __future__ import annotations

import re
import uuid
from contextvars import ContextVar

_SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")

correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="-")
request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")
actor_id_ctx: ContextVar[str] = ContextVar("actor_id", default="anonymous")
source_ip_ctx: ContextVar[str] = ContextVar("source_ip", default="0.0.0.0")


def sanitize_trace_id(candidate: str | None) -> str:
    """Valida o genera un identificador seguro de correlacion/solicitud."""
    if candidate:
        stripped = candidate.strip()
        if _SAFE_ID_PATTERN.match(stripped):
            return stripped
    return str(uuid.uuid4())


def get_correlation_id() -> str:
    """Devuelve el correlation_id activo en el contexto actual."""
    return correlation_id_ctx.get()


def get_request_id() -> str:
    """Devuelve el request_id activo en el contexto actual."""
    return request_id_ctx.get()


def get_actor_id() -> str:
    """Devuelve el actor_id activo en el contexto actual."""
    return actor_id_ctx.get()


def get_source_ip() -> str:
    """Devuelve la IP de origen activa en el contexto actual."""
    return source_ip_ctx.get()
