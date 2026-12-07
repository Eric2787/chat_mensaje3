"""Validacion en tiempo constante de tokens entre microservicios."""

from __future__ import annotations

import hmac


def verify_service_token(provided_token: str | None, expected_token: str) -> bool:
    """Compara tokens de servicio usando hmac.compare_digest para evitar timing attacks."""
    if not provided_token or not expected_token:
        return False
    return hmac.compare_digest(provided_token.encode("utf-8"), expected_token.encode("utf-8"))
