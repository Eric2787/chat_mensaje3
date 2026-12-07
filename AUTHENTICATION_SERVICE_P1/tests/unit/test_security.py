"""Pruebas unitarias de criptografia, hashing, rate limiter y circuit breaker."""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.domain.exceptions.auth_exceptions import (
    ExternalServiceUnavailableError,
    TokenExpiredOrInvalidError,
)
from app.domain.value_objects.role import Role
from app.infrastructure.clients.circuit_breaker import CircuitBreaker, CircuitState
from app.infrastructure.logging.logger import mask_sensitive_data
from app.security.jwt_provider import RS256JwtProvider
from app.security.password_hasher import Argon2PasswordService
from app.security.rate_limiter import SlidingWindowRateLimiter
from app.security.token_generator import generate_opaque_refresh_token, hash_refresh_token


def test_argon2_hash_and_verify() -> None:
    """Verifica hashing Argon2id y rechazo de contrasena incorrecta."""
    hasher = Argon2PasswordService(time_cost=2, memory_cost=16384, parallelism=1)
    hashed = hasher.hash_password("S3gura!Clave#2026")
    assert hashed.startswith("$argon2id$")
    assert hasher.verify_password(hashed, "S3gura!Clave#2026") is True
    assert hasher.verify_password(hashed, "OtraClave!2026") is False


def test_rs256_jwt_issue_and_verify(tmp_path: Path) -> None:
    """Valida firma RS256 y claims requeridos."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv = tmp_path / "priv.pem"
    pub = tmp_path / "pub.pem"
    priv.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    pub.write_bytes(
        key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    provider = RS256JwtProvider(
        private_key_path=str(priv),
        public_key_path=str(pub),
        issuer="chat.auth",
        audience="chat.api",
        access_token_expire_minutes=15,
    )
    token, expires_in, jti = provider.create_access_token(
        user_id="user-123",
        role=Role.MODERATOR,
        session_id="sess-456",
    )
    assert expires_in == 900
    claims = provider.verify_access_token(token)
    assert claims.sub == "user-123"
    assert claims.role == Role.MODERATOR
    assert claims.sid == "sess-456"
    assert claims.jti == jti

    with pytest.raises(TokenExpiredOrInvalidError):
        provider.verify_access_token(token + "tamper")


def test_refresh_token_sha256_hashing() -> None:
    """Confirma alta entropia y hash SHA-256 determinista de 64 hex."""
    raw = generate_opaque_refresh_token()
    digest = hash_refresh_token(raw)
    assert len(raw) >= 48
    assert len(digest) == 64
    assert digest == hash_refresh_token(raw)


@pytest.mark.asyncio
async def test_sliding_window_rate_limiter() -> None:
    """Valida bloqueo cuando se excede el limite en la ventana."""
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    ok1, _ = await limiter.check_and_consume("127.0.0.1:alice")
    ok2, _ = await limiter.check_and_consume("127.0.0.1:alice")
    ok3, retry = await limiter.check_and_consume("127.0.0.1:alice")
    assert ok1 is True
    assert ok2 is True
    assert ok3 is False
    assert retry >= 1


@pytest.mark.asyncio
async def test_circuit_breaker_opens_on_failures() -> None:
    """Valida apertura del circuit breaker al alcanzar el umbral."""
    cb = CircuitBreaker(name="test", failure_threshold=2, recovery_timeout_seconds=30.0)
    assert cb.state == CircuitState.CLOSED
    await cb.record_failure()
    await cb.record_failure()
    assert cb.state == CircuitState.OPEN
    with pytest.raises(ExternalServiceUnavailableError):
        await cb.before_call()


def test_mask_sensitive_data() -> None:
    """Valida enmascaramiento de secretos en estructuras de log."""
    masked = mask_sensitive_data(
        {"username": "alice", "password": "secret", "nested": {"refresh_token": "abc"}}
    )
    assert masked["username"] == "alice"
    assert masked["password"] == "***REDACTED***"
    assert masked["nested"]["refresh_token"] == "***REDACTED***"
