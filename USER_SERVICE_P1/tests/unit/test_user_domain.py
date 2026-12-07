"""Pruebas unitarias de verificacion JWT RS256, circuit breaker y mascara de logs."""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.domain.exceptions.user_exceptions import (
    ExternalServiceUnavailableError,
    TokenInvalidError,
)
from app.domain.value_objects.role import Role
from app.infrastructure.clients.circuit_breaker import CircuitBreaker, CircuitState
from app.infrastructure.logging.logger import mask_sensitive_data
from app.security.jwt_verifier import RS256JwtVerifier
from tests.conftest import make_test_jwt


def test_jwt_verifier_validates_rs256_public_key(tmp_path: Path) -> None:
    """Valida verificacion RS256 usando solo la llave publica."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_path = tmp_path / "pub.pem"
    pub_path.write_bytes(
        key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    verifier = RS256JwtVerifier(
        public_key_path=str(pub_path),
        issuer="chat_distribuido_p1.auth",
        audience="chat_distribuido_p1.api",
    )
    token = make_test_jwt(key, user_id="u-100", role=Role.ADMIN)
    principal = verifier.verify_token(token)
    assert principal.user_id == "u-100"
    assert principal.role == Role.ADMIN

    with pytest.raises(TokenInvalidError):
        verifier.verify_token(token + "invalid")


@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_threshold() -> None:
    """Verifica transicion CLOSED -> OPEN del circuit breaker."""
    cb = CircuitBreaker(name="db", failure_threshold=2, recovery_timeout_seconds=30.0)
    assert cb.state == CircuitState.CLOSED
    await cb.record_failure()
    await cb.record_failure()
    assert cb.state == CircuitState.OPEN
    with pytest.raises(ExternalServiceUnavailableError):
        await cb.before_call()


def test_mask_sensitive_data() -> None:
    """Valida ocultamiento de tokens y secretos en logs."""
    result = mask_sensitive_data({"user_id": "u-1", "authorization": "Bearer xyz"})
    assert result["user_id"] == "u-1"
    assert result["authorization"] == "***REDACTED***"
