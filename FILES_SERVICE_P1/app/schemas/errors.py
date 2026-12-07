"""Contrato uniforme de respuestas de error HTTP."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorPayload(BaseModel):
    """Detalle interno del objeto de error normalizado."""

    code: str
    message: str
    correlation_id: str
    details: list[dict[str, Any]] = Field(default_factory=list)


class NormalizedErrorResponse(BaseModel):
    """Sobre obligatorio {"error": ...} para respuestas >= 400."""

    error: ErrorPayload
