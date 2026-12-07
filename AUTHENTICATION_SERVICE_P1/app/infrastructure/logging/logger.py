"""Logger JSON estructurado con RotatingFileHandler y enmascaramiento de secretos."""

from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from app.utils.datetime_utils import utc_now

SENSITIVE_KEYS = frozenset(
    {
        "password",
        "current_password",
        "new_password",
        "password_hash",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "authorization",
        "x-service-token",
        "internal_service_token",
        "service_client_secret",
        "token_hash_sha256",
        "private_key",
    }
)


def mask_sensitive_data(data: Any) -> Any:
    """Enmascara recursivamente claves sensibles en diccionarios y listas."""
    if isinstance(data, dict):
        masked: dict[str, Any] = {}
        for key, value in data.items():
            lowered = str(key).lower()
            if lowered in SENSITIVE_KEYS or any(s in lowered for s in ("password", "secret", "token")):
                masked[str(key)] = "***REDACTED***"
            else:
                masked[str(key)] = mask_sensitive_data(value)
        return masked
    if isinstance(data, list):
        return [mask_sensitive_data(item) for item in data]
    return data


class JsonFormatter(logging.Formatter):
    """Formateador JSON que garantiza los 14 campos obligatorios."""

    def __init__(self, *, service_name: str, service_instance_id: str) -> None:
        super().__init__()
        self._service_name = service_name
        self._service_instance_id = service_instance_id

    def format(self, record: logging.LogRecord) -> str:
        """Serializa el registro de log en una linea JSON estructurada."""
        extra_fields = getattr(record, "structured_fields", {})
        if not isinstance(extra_fields, dict):
            extra_fields = {}

        payload: dict[str, Any] = {
            "timestamp_utc": utc_now().isoformat(),
            "level": record.levelname,
            "service_name": self._service_name,
            "service_instance_id": self._service_instance_id,
            "event_name": extra_fields.get("event_name", record.getMessage()),
            "correlation_id": extra_fields.get("correlation_id", "none"),
            "request_id": extra_fields.get("request_id", "none"),
            "actor_id": extra_fields.get("actor_id", "anonymous"),
            "source_ip": extra_fields.get("source_ip", "unknown"),
            "method": extra_fields.get("method", "INTERNAL"),
            "path": extra_fields.get("path", "/"),
            "status_code": extra_fields.get("status_code", 0),
            "duration_ms": extra_fields.get("duration_ms", 0.0),
            "result": extra_fields.get("result", "INFO"),
        }
        details = extra_fields.get("details")
        if details is not None:
            payload["details"] = mask_sensitive_data(details)
        return json.dumps(payload, ensure_ascii=False, default=str)


class StructuredLogger:
    """Wrapper tipado para emitir logs JSON consistentes."""

    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger

    def log_event(
        self,
        *,
        level: int,
        event_name: str,
        correlation_id: str = "none",
        request_id: str = "none",
        actor_id: str = "anonymous",
        source_ip: str = "unknown",
        method: str = "INTERNAL",
        path: str = "/",
        status_code: int = 0,
        duration_ms: float = 0.0,
        result: str = "SUCCESS",
        details: dict[str, Any] | None = None,
    ) -> None:
        """Emite un evento estructurado con los 14 campos requeridos."""
        self._logger.log(
            level,
            event_name,
            extra={
                "structured_fields": {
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
                    "details": details,
                }
            },
        )


def configure_logging(
    *,
    service_name: str,
    service_instance_id: str,
    log_level: str,
    log_file_path: str,
    max_bytes: int,
    backup_count: int,
) -> StructuredLogger:
    """Configura handlers de consola y archivo rotativo con formato JSON."""
    log_path = Path(log_file_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(service_name)
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    logger.propagate = False
    logger.handlers.clear()

    formatter = JsonFormatter(
        service_name=service_name,
        service_instance_id=service_instance_id,
    )

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        filename=log_path,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    logger.addHandler(stream_handler)
    logger.addHandler(file_handler)

    return StructuredLogger(logger)
