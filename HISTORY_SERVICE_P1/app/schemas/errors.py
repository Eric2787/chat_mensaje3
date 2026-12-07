"""Esquema normalizado de error HTTP para HISTORY_SERVICE_P1."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorPayload(BaseModel):
    """Cuerpo interno de error normalizado."""

    code: str
    message: str
    correlation_id: str
    details: list[dict[str, Any]] = Field(default_factory=list)


class NormalizedErrorResponse(BaseModel):
    """Envoltorio JSON obligatorio para errores HTTP."""

    error: ErrorPayload
