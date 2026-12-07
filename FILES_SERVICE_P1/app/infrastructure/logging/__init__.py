"""Modulo de logging JSON estructurado para FILES_SERVICE_P1."""

from __future__ import annotations

__all__ = ["configure_logging", "get_logger", "log_structured_event", "mask_sensitive_value"]

from app.infrastructure.logging.logger import (
    configure_logging,
    get_logger,
    log_structured_event,
    mask_sensitive_value,
)
