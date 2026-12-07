"""Validador estricto contra datos sensibles en eventos de auditoria."""

from __future__ import annotations

import re
from typing import Any

from app.domain.exceptions.audit_exceptions import SensitiveAuditDataError
from app.utils.metrics import metrics_registry

FORBIDDEN_AUDIT_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "password_hash",
        "passphrase",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "id_token",
        "authorization",
        "x-service-token",
        "oracle_password",
        "master_key",
        "hmac_key",
        "private_key",
        "plaintext",
        "message_body",
        "raw_message",
        "api_key",
        "credential",
    }
)

_JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_PEM_KEY_PATTERN = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
_ORACLE_CONN_PATTERN = re.compile(r"(oracle_password|password\s*=)", re.IGNORECASE)


def _scan_value(value: Any, path: str, offending: list[str]) -> None:
    """Inspecciona recursivamente diccionarios, listas y cadenas en busca de secretos."""
    if isinstance(value, dict):
        for key, item in value.items():
            key_str = str(key)
            lowered = key_str.lower()
            next_path = f"{path}.{key_str}" if path else key_str
            if any(forbidden in lowered for forbidden in FORBIDDEN_AUDIT_KEYS):
                offending.append(next_path)
            else:
                _scan_value(item, next_path, offending)
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            _scan_value(item, f"{path}[{idx}]", offending)
    elif isinstance(value, str):
        if (
            _JWT_PATTERN.search(value)
            or _PEM_KEY_PATTERN.search(value)
            or _ORACLE_CONN_PATTERN.search(value)
        ):
            offending.append(path or "string_value")


def validate_no_sensitive_audit_content(
    *,
    metadata: dict[str, Any],
    action: str,
    resource_id: str,
) -> None:
    """Rechaza eventos que contengan llaves o patrones de secretos/mensajes en claro."""
    offending: list[str] = []
    _scan_value(metadata, "metadata", offending)
    _scan_value(action, "action", offending)
    _scan_value(resource_id, "resource_id", offending)
    if offending:
        metrics_registry.inc("audit_events_rejected_total", {"reason": "sensitive_data"})
        raise SensitiveAuditDataError(
            "Evento de auditoria rechazado por contener claves o patrones sensibles prohibidos.",
            offending_keys=offending,
        )
