"""Logger JSON estructurado con enmascaramiento de secretos y RotatingFileHandler."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "password_hash",
        "passphrase",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "token_hash_sha256",
        "authorization",
        "x-service-token",
        "oracle_password",
        "private_key",
        "master_key",
        "hmac_key",
        "plaintext",
    }
)


def mask_sensitive_data(payload: Any) -> Any:
    """Enmascara recursivamente campos sensibles en diccionarios y listas."""
    if isinstance(payload, dict):
        sanitized: dict[str, Any] = {}
        for key, value in payload.items():
            lowered = str(key).lower()
            if any(sensitive in lowered for sensitive in SENSITIVE_KEYS):
                sanitized[key] = "***MASKED***"
            else:
                sanitized[key] = mask_sensitive_data(value)
        return sanitized
    if isinstance(payload, list):
        return [mask_sensitive_data(item) for item in payload]
    return payload


class JsonLogFormatter(logging.Formatter):
    """Formateador JSON con los 14 campos obligatorios de observabilidad."""

    def __init__(self, service_name: str, service_instance_id: str) -> None:
        """Inicializa el formateador con metadatos del servicio."""
        super().__init__()
        self._service_name = service_name
        self._service_instance_id = service_instance_id

    def format(self, record: logging.LogRecord) -> str:
        """Serializa el registro de log como linea JSON segura."""
        extra_fields = getattr(record, "structured_fields", {})
        if not isinstance(extra_fields, dict):
            extra_fields = {}
        sanitized_extra = mask_sensitive_data(extra_fields)

        payload: dict[str, Any] = {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "service_name": self._service_name,
            "service_instance_id": self._service_instance_id,
            "event_name": sanitized_extra.get("event_name", record.getMessage()),
            "correlation_id": sanitized_extra.get("correlation_id", ""),
            "request_id": sanitized_extra.get("request_id", ""),
            "actor_id": sanitized_extra.get("actor_id", "system"),
            "source_ip": sanitized_extra.get("source_ip", "127.0.0.1"),
            "method": sanitized_extra.get("method", "INTERNAL"),
            "path": sanitized_extra.get("path", ""),
            "status_code": sanitized_extra.get("status_code", 0),
            "duration_ms": sanitized_extra.get("duration_ms", 0.0),
            "result": sanitized_extra.get("result", "INFO"),
        }
        for key, value in sanitized_extra.items():
            if key not in payload:
                payload[key] = value
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logger(
    service_name: str,
    service_instance_id: str,
    log_level: str,
    log_file_path: str,
    max_bytes: int,
    backup_count: int,
) -> logging.Logger:
    """Configura logger JSON con salida a consola y RotatingFileHandler."""
    logger = logging.getLogger(service_name)
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    logger.propagate = False
    for existing_handler in list(logger.handlers):
        existing_handler.close()
    logger.handlers.clear()

    formatter = JsonLogFormatter(
        service_name=service_name,
        service_instance_id=service_instance_id,
    )

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    log_path = Path(log_file_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        filename=str(log_path),
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    return logger


def log_structured(
    logger: logging.Logger,
    level: int,
    event_name: str,
    *,
    correlation_id: str = "",
    request_id: str = "",
    actor_id: str = "system",
    source_ip: str = "127.0.0.1",
    method: str = "INTERNAL",
    path: str = "",
    status_code: int = 0,
    duration_ms: float = 0.0,
    result: str = "OK",
    **extra: Any,
) -> None:
    """Emite un evento JSON estructurado con los 14 campos obligatorios."""
    fields: dict[str, Any] = {
        "event_name": event_name,
        "correlation_id": correlation_id,
        "request_id": request_id,
        "actor_id": actor_id,
        "source_ip": source_ip,
        "method": method,
        "path": path,
        "status_code": status_code,
        "duration_ms": round(duration_ms, 3),
        "result": result,
    }
    fields.update(extra)
    logger.log(level, event_name, extra={"structured_fields": fields})
