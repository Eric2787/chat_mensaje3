"""Logger JSON estructurado con enmascaramiento y RotatingFileHandler."""

from __future__ import annotations

import json
import logging
import re
import socket
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from app.utils.correlation import (
    get_actor_id,
    get_correlation_id,
    get_request_id,
    get_source_ip,
)
from app.utils.time_utils import format_utc_iso, utc_now

_SENSITIVE_KEY_MARKERS = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "token",
        "authorization",
        "x-service-token",
        "service_auth_token",
        "cursor_hmac_secret",
        "jwt",
        "private_key",
        "plaintext",
        "content",
        "message_body",
        "encrypted_payload",
        "ciphertext",
        "cookie",
        "set-cookie",
        "api_key",
    }
)

_BEARER_REGEX = re.compile(r"(Bearer\s+)[A-Za-z0-9._-]+", re.IGNORECASE)


def mask_sensitive_value(key: str, value: Any) -> Any:
    """Enmascara recursivamente claves sensibles y nunca expone texto plano ni cifrado."""
    normalized_key = key.strip().lower()
    if any(marker in normalized_key for marker in _SENSITIVE_KEY_MARKERS):
        return "[REDACTED]"

    if isinstance(value, dict):
        return {str(k): mask_sensitive_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_sensitive_value(key, item) for item in value]
    if isinstance(value, str):
        return _BEARER_REGEX.sub(r"\1[REDACTED]", value)
    return value


class StructuredJsonFormatter(logging.Formatter):
    """Formateador JSON con los 14 campos obligatorios de observabilidad."""

    def __init__(self, service_name: str, service_instance_id: str) -> None:
        """Inicializa el formateador con la identidad del servicio."""
        super().__init__()
        self._service_name = service_name
        self._service_instance_id = service_instance_id

    def format(self, record: logging.LogRecord) -> str:
        """Serializa el registro como JSON de una sola linea."""
        payload: dict[str, Any] = {
            "timestamp_utc": format_utc_iso(utc_now()),
            "level": record.levelname,
            "service_name": self._service_name,
            "service_instance_id": self._service_instance_id,
            "event_name": getattr(record, "event_name", record.getMessage()),
            "correlation_id": getattr(record, "correlation_id", get_correlation_id()),
            "request_id": getattr(record, "request_id", get_request_id()),
            "actor_id": getattr(record, "actor_id", get_actor_id()),
            "source_ip": getattr(record, "source_ip", get_source_ip()),
            "method": getattr(record, "method", "-"),
            "path": getattr(record, "path", "-"),
            "status_code": getattr(record, "status_code", 0),
            "duration_ms": round(float(getattr(record, "duration_ms", 0.0)), 3),
            "result": getattr(record, "result", "INFO"),
        }

        extra_details = getattr(record, "details", None)
        if isinstance(extra_details, dict) and extra_details:
            payload["details"] = mask_sensitive_value("details", extra_details)

        if record.exc_info and record.exc_info[1] is not None:
            payload["exception_type"] = type(record.exc_info[1]).__name__

        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_logging(
    service_name: str,
    log_level: str,
    log_dir: Path,
    max_bytes: int,
    backup_count: int,
) -> logging.Logger:
    """Configura el logger principal con consola y RotatingFileHandler."""
    log_dir.mkdir(parents=True, exist_ok=True)
    instance_id = f"{socket.gethostname()}-{service_name.lower()}"
    formatter = StructuredJsonFormatter(
        service_name=service_name,
        service_instance_id=instance_id,
    )

    logger = logging.getLogger("history_service_p1")
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    logger.propagate = False
    logger.handlers.clear()

    stream_handler = logging.StreamHandler(stream=sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    file_handler = RotatingFileHandler(
        filename=str(log_dir / "history_service_p1.log"),
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    return logger


def get_logger() -> logging.Logger:
    """Devuelve el logger estructurado de HISTORY_SERVICE_P1."""
    return logging.getLogger("history_service_p1")


def log_structured_event(
    level: int,
    event_name: str,
    result: str,
    method: str = "-",
    path: str = "-",
    status_code: int = 0,
    duration_ms: float = 0.0,
    actor_id: str | None = None,
    correlation_id: str | None = None,
    request_id: str | None = None,
    source_ip: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Emite un evento estructurado garantizando los 14 campos obligatorios."""
    logger = get_logger()
    logger.log(
        level,
        event_name,
        extra={
            "event_name": event_name,
            "correlation_id": correlation_id or get_correlation_id(),
            "request_id": request_id or get_request_id(),
            "actor_id": actor_id or get_actor_id(),
            "source_ip": source_ip or get_source_ip(),
            "method": method,
            "path": path,
            "status_code": status_code,
            "duration_ms": duration_ms,
            "result": result,
            "details": details or {},
        },
    )
