"""Esquema normalizado de respuesta de error HTTP."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Detalle estructurado de un error de validacion o contexto."""

    code: str | None = None
    field: str | None = None
    message: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class ErrorPayload(BaseModel):
    """Cuerpo interno de error normalizado."""

    code: str
    message: str
    correlation_id: str
    details: list[dict[str, Any]] = Field(default_factory=list)


class NormalizedErrorResponse(BaseModel):
    """Envoltorio JSON obligatorio para errores HTTP."""

    error: ErrorPayload
