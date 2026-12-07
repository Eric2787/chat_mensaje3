"""Logging estructurado JSON con enmascaramiento de secretos y rotacion de archivos."""

from __future__ import annotations

import contextvars
import json
import logging
import uuid
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

CORRELATION_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default="-"
)
REQUEST_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
ACTOR_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("actor_id", default="anonymous")
SOURCE_IP_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("source_ip", default="-")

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
        "x-service-token",
        "service_token",
        "jwt",
        "private_key",
        "otp",
        "pin",
        "ciphertext",
        "shared_secret",
        "api_key",
    }
)


def mask_sensitive_data(value: Any) -> Any:
    """Enmascara recursivamente claves sensibles en diccionarios y listas."""
    if isinstance(value, dict):
        masked: dict[str, Any] = {}
        for key, item in value.items():
            normalized_key = str(key).strip().lower()
            if normalized_key in SENSITIVE_KEYS or any(
                sensitive in normalized_key
                for sensitive in ("password", "secret", "token", "authorization", "private_key")
            ):
                masked[key] = "[REDACTED]"
            else:
                masked[key] = mask_sensitive_data(item)
        return masked
    if isinstance(value, list):
        return [mask_sensitive_data(entry) for entry in value]
    if isinstance(value, tuple):
        return tuple(mask_sensitive_data(entry) for entry in value)
    return value


class StructuredJsonFormatter(logging.Formatter):
    """Formateador JSON con los 14 campos obligatorios de observabilidad."""

    def __init__(self, service_name: str, instance_id: str = SERVICE_INSTANCE_ID) -> None:
        """Inicializa el formateador con el nombre e instancia del servicio."""
        super().__init__()
        self._service_name = service_name
        self._instance_id = instance_id

    def format(self, record: logging.LogRecord) -> str:
        """Serializa un LogRecord en una linea JSON segura y normalizada."""
        raw_extra = getattr(record, "extra_fields", {})
        extra_fields = mask_sensitive_data(raw_extra) if isinstance(raw_extra, dict) else {}

        payload: dict[str, Any] = {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "service_name": self._service_name,
            "service_instance_id": self._instance_id,
            "event_name": getattr(record, "event_name", "gateway_log"),
            "correlation_id": getattr(record, "correlation_id", CORRELATION_ID_CTX.get()),
            "request_id": getattr(record, "request_id", REQUEST_ID_CTX.get()),
            "actor_id": getattr(record, "actor_id", ACTOR_ID_CTX.get()),
            "source_ip": getattr(record, "source_ip", SOURCE_IP_CTX.get()),
            "method": getattr(record, "method", "-"),
            "path": getattr(record, "path", "-"),
            "status_code": getattr(record, "status_code", 0),
            "duration_ms": getattr(record, "duration_ms", 0.0),
            "result": getattr(record, "result", "info"),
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
    """Configura logging JSON en stdout y RotatingFileHandler sin duplicar handlers."""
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
        filename=log_dir / "gateway_service.log",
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
    actor_id: str | None = None,
    source_ip: str | None = None,
    correlation_id: str | None = None,
    request_id: str | None = None,
    extra_fields: dict[str, Any] | None = None,
) -> None:
    """Emite un registro JSON estructurado con todos los campos requeridos."""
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
            "actor_id": actor_id if actor_id is not None else ACTOR_ID_CTX.get(),
            "source_ip": source_ip if source_ip is not None else SOURCE_IP_CTX.get(),
            "correlation_id": (
                correlation_id if correlation_id is not None else CORRELATION_ID_CTX.get()
            ),
            "request_id": request_id if request_id is not None else REQUEST_ID_CTX.get(),
            "extra_fields": extra_fields or {},
        },
    )
