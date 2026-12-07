"""Manejo de correlation_id y request_id en contexto asincrono."""

from __future__ import annotations

import uuid
from contextvars import ContextVar

_CORRELATION_ID: ContextVar[str] = ContextVar("correlation_id", default="")
_REQUEST_ID: ContextVar[str] = ContextVar("request_id", default="")
_ACTOR_ID: ContextVar[str] = ContextVar("actor_id", default="anonymous")


def set_request_context(
    correlation_id: str | None = None,
    request_id: str | None = None,
    actor_id: str | None = None,
) -> tuple[str, str, str]:
    """Inicializa y retorna los identificadores de trazabilidad de la peticion."""
    corr = (correlation_id or "").strip() or str(uuid.uuid4())
    req = (request_id or "").strip() or str(uuid.uuid4())
    actor = (actor_id or "").strip() or "anonymous"
    _CORRELATION_ID.set(corr)
    _REQUEST_ID.set(req)
    _ACTOR_ID.set(actor)
    return corr, req, actor


def get_correlation_id() -> str:
    """Obtiene el correlation_id actual o genera uno nuevo."""
    val = _CORRELATION_ID.get()
    return val if val else str(uuid.uuid4())


def get_request_id() -> str:
    """Obtiene el request_id actual o genera uno nuevo."""
    val = _REQUEST_ID.get()
    return val if val else str(uuid.uuid4())


def get_actor_id() -> str:
    """Obtiene el actor_id actual."""
    return _ACTOR_ID.get() or "anonymous"


def set_actor_id(actor_id: str) -> None:
    """Actualiza el actor_id del contexto actual."""
    _ACTOR_ID.set(actor_id.strip() or "anonymous")
