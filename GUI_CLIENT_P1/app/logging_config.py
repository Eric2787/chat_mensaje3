"""Logging estructurado JSON para el cliente GUI sin exposicion de secretos."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

SERVICE_INSTANCE_ID: str = str(uuid.uuid4())

SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "current_password",
        "new_password",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "jwt",
        "pin",
        "otp",
    }
)


def mask_sensitive_data(value: Any) -> Any:
    """Enmascara recursivamente campos sensibles en diccionarios y listas."""
    if isinstance(value, dict):
        masked: dict[str, Any] = {}
        for key, item in value.items():
            normalized = str(key).strip().lower()
            if normalized in SENSITIVE_KEYS or any(
                marker in normalized
                for marker in ("password", "secret", "token", "authorization")
            ):
                masked[key] = "[REDACTED]"
            else:
                masked[key] = mask_sensitive_data(item)
        return masked
    if isinstance(value, list):
        return [mask_sensitive_data(entry) for entry in value]
    return value


class StructuredJsonFormatter(logging.Formatter):
    """Formateador JSON con los 14 campos de trazabilidad del sistema."""

    def __init__(self, service_name: str, instance_id: str = SERVICE_INSTANCE_ID) -> None:
        """Inicializa el formateador para GUI_CLIENT_P1."""
        super().__init__()
        self._service_name = service_name
        self._instance_id = instance_id

    def format(self, record: logging.LogRecord) -> str:
        """Serializa el registro de log a JSON."""
        raw_extra = getattr(record, "extra_fields", {})
        extra_fields = mask_sensitive_data(raw_extra) if isinstance(raw_extra, dict) else {}

        payload: dict[str, Any] = {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "service_name": self._service_name,
            "service_instance_id": self._instance_id,
            "event_name": getattr(record, "event_name", "gui_event"),
            "correlation_id": getattr(record, "correlation_id", "-"),
            "request_id": getattr(record, "request_id", "-"),
            "actor_id": getattr(record, "actor_id", "anonymous"),
            "source_ip": getattr(record, "source_ip", "local"),
            "method": getattr(record, "method", "-"),
            "path": getattr(record, "path", "-"),
            "status_code": getattr(record, "status_code", 0),
            "duration_ms": getattr(record, "duration_ms", 0.0),
            "result": getattr(record, "result", "ok"),
            "message": record.getMessage(),
        }
        if extra_fields:
            payload["details"] = extra_fields
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(
    service_name: str,
    log_dir: Path,
    log_level: str,
    max_bytes: int,
    backup_count: int,
) -> logging.Logger:
    """Configura archivo rotativo JSON y salida estandar."""
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(service_name)
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    logger.propagate = False

    for existing in list(logger.handlers):
        existing.close()
        logger.removeHandler(existing)

    formatter = StructuredJsonFormatter(service_name=service_name)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    file_handler = RotatingFileHandler(
        filename=log_dir / "gui_client.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    return logger


def log_event(
    logger: logging.Logger,
    level: int,
    event_name: str,
    message: str,
    *,
    method: str = "-",
    path: str = "-",
    status_code: int = 0,
    duration_ms: float = 0.0,
    result: str = "ok",
    actor_id: str = "anonymous",
    correlation_id: str = "-",
    request_id: str = "-",
    extra_fields: dict[str, Any] | None = None,
) -> None:
    """Registra un evento estructurado seguro."""
    logger.log(
        level,
        message,
        extra={
            "event_name": event_name,
            "method": method,
            "path": path,
            "status_code": status_code,
            "duration_ms": round(duration_ms, 3),
            "result": result,
            "actor_id": actor_id,
            "source_ip": "local",
            "correlation_id": correlation_id,
            "request_id": request_id,
            "extra_fields": extra_fields or {},
        },
    )
