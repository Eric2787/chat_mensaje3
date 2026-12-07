"""Fixtures efimeros de prueba para GATEWAY_SERVICE_P1."""

from __future__ import annotations

import base64
import json
import secrets
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from pydantic import SecretStr

from app.settings import Settings


def _b64url(data: bytes) -> str:
    """Codifica bytes en Base64URL sin padding."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_ephemeral_rsa_pair() -> tuple[rsa.RSAPrivateKey, str]:
    """Genera un par RSA efimero en memoria para pruebas unitarias y de seguridad."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return private_key, public_pem


def sign_rs256_jwt(
    private_key: rsa.RSAPrivateKey,
    *,
    sub: str = "user-123",
    role: str = "USER",
    iss: str = "AUTHENTICATION_SERVICE_P1",
    aud: str = "chat_distribuido_p1",
    exp_offset: int = 300,
    token_type: str = "access",
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Firma un JWT RS256 efimero para pruebas."""
    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    payload: dict[str, Any] = {
        "sub": sub,
        "role": role,
        "iss": iss,
        "aud": aud,
        "iat": now,
        "exp": now + exp_offset,
        "jti": str(uuid.uuid4()),
        "token_type": token_type,
    }
    if extra_claims:
        payload.update(extra_claims)
    header_b64 = _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{header_b64}.{payload_b64}.{_b64url(signature)}"


@pytest.fixture()
def rsa_keypair() -> tuple[rsa.RSAPrivateKey, str]:
    """Provee un par RSA efimero por test."""
    return generate_ephemeral_rsa_pair()


@pytest.fixture()
def gateway_secret() -> str:
    """Genera un secreto compartido efimero para X-Service-Token."""
    return secrets.token_hex(32)


@pytest.fixture()
def gateway_settings(
    tmp_path: Path,
    rsa_keypair: tuple[rsa.RSAPrivateKey, str],
    gateway_secret: str,
) -> Settings:
    """Construye Settings de prueba aislados sin depender de archivos .env reales."""
    _, public_pem = rsa_keypair
    return Settings(
        ENVIRONMENT="test",
        LOG_DIR=tmp_path / "logs",
        JWT_PUBLIC_KEY_PEM=public_pem,
        JWT_ISSUER="AUTHENTICATION_SERVICE_P1",
        JWT_AUDIENCE="chat_distribuido_p1",
        SERVICE_TOKEN_SHARED_SECRET=SecretStr(gateway_secret),
        AUTH_SERVICE_URL="https://auth.internal.local:8001",
        USER_SERVICE_URL="https://user.internal.local:8002",
        MESSAGE_SERVICE_URL="https://message.internal.local:8003",
        MESSAGE_WS_URL="wss://message.internal.local:8003/ws/chat",
        HISTORY_SERVICE_URL="https://history.internal.local:8004",
        AUDIT_SERVICE_URL="https://audit.internal.local:8005",
        FILES_SERVICE_URL="https://files.internal.local:8008",
        CORS_ALLOWED_ORIGINS=["https://client.local:8443"],
        MAX_REQUEST_SIZE_BYTES=4096,
        MAX_FILE_UPLOAD_SIZE_BYTES=65536,
        RATE_LIMIT_WINDOW_SECONDS=60,
        RATE_LIMIT_IP_MAX_REQUESTS=50,
        RATE_LIMIT_ACTOR_MAX_REQUESTS=50,
        RETRY_MAX_ATTEMPTS=3,
        RETRY_BASE_DELAY_SECONDS=0.01,
        RETRY_MAX_DELAY_SECONDS=0.05,
        CIRCUIT_BREAKER_FAILURE_THRESHOLD=2,
        CIRCUIT_BREAKER_RECOVERY_TIMEOUT_SECONDS=1.0,
        CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS=1,
    )
