"""Emision de tokens efimeros X-Service-Token HMAC-SHA256 hacia microservicios internos."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from typing import Any


def _b64url_encode(data: bytes) -> str:
    """Codifica bytes en Base64URL sin padding '='."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    """Decodifica un segmento Base64URL sin padding."""
    padded = segment + "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


class ServiceTokenMinter:
    """Genera tokens efimeros firmados con HMAC-SHA256 para llamadas internas."""

    def __init__(self, shared_secret: str, issuer: str, ttl_seconds: int = 60) -> None:
        """Inicializa el emisor con el secreto compartido y tiempo de vida."""
        self._secret_bytes = shared_secret.encode("utf-8")
        self._issuer = issuer
        self._ttl_seconds = ttl_seconds

    def mint(
        self,
        *,
        audience: str,
        actor_id: str,
        actor_role: str,
        correlation_id: str,
    ) -> str:
        """Acuna un token efimero v1.<payload>.<hmac> con expiracion corta."""
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": self._issuer,
            "aud": audience,
            "sub": actor_id,
            "role": actor_role,
            "cid": correlation_id,
            "jti": str(uuid.uuid4()),
            "iat": now,
            "exp": now + self._ttl_seconds,
        }
        payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        payload_b64 = _b64url_encode(payload_bytes)
        signing_input = f"v1.{payload_b64}".encode("ascii")
        sig = hmac.new(self._secret_bytes, signing_input, hashlib.sha256).digest()
        return f"v1.{payload_b64}.{_b64url_encode(sig)}"


def verify_service_token(
    token: str,
    *,
    shared_secret: str,
    expected_audience: str,
) -> dict[str, Any]:
    """Verifica firma y vigencia de un X-Service-Token HMAC-SHA256."""
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "v1":
        raise ValueError("Formato de X-Service-Token invalido.")

    _, payload_b64, sig_b64 = parts
    signing_input = f"v1.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(
        shared_secret.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()
    actual_sig = _b64url_decode(sig_b64)
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("Firma de X-Service-Token invalida.")

    payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    if payload.get("aud") != expected_audience:
        raise ValueError("Audiencia de X-Service-Token invalida.")
    if int(time.time()) > int(payload.get("exp", 0)):
        raise ValueError("X-Service-Token expirado.")
    return payload
