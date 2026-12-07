"""Configuracion y fixtures compartidos para pruebas de MESSAGE_SERVICE_P1."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from pydantic import SecretStr

from settings import Settings


@pytest.fixture
def test_jwt_secret() -> str:
    """Devuelve secreto efimero exclusivo para pruebas unitarias e integracion."""
    return "pytest-hs256-signing-secret-minimum-32-chars"


@pytest.fixture
def test_settings(tmp_path: Path, test_jwt_secret: str) -> Settings:
    """Construye Settings de prueba aislados sin secretos persistentes ni red externa."""
    return Settings(
        service_name="MESSAGE_SERVICE_P1",
        service_version="1.0.0",
        environment="test",
        host="127.0.0.1",
        port=8003,
        log_dir=tmp_path / "logs",
        cors_allowed_origins=["https://localhost:8443"],
        jwt_algorithm="HS256",
        jwt_issuer="AUTH_SERVICE_P1",
        jwt_audience="chat_distribuido_p1",
        jwt_secret_key=SecretStr(test_jwt_secret),
        service_auth_token=SecretStr("pytest-internal-service-token-value"),
        database_service_url="https://localhost:8007",
        encryption_service_url="https://localhost:8005",
        audit_service_url="https://localhost:8006",
        tls_enabled=False,
        max_message_size_bytes=256,
        ws_heartbeat_interval_seconds=5.0,
        ws_idle_timeout_seconds=15.0,
        ws_max_connections_per_user=2,
    )


def make_test_jwt(
    user_id: str,
    secret: str,
    *,
    issuer: str = "AUTH_SERVICE_P1",
    audience: str = "chat_distribuido_p1",
    expired: bool = False,
) -> str:
    """Genera un JWT HS256 firmado para escenarios de prueba."""
    now = datetime.now(tz=UTC)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(minutes=30)
    payload = {
        "sub": user_id,
        "iss": issuer,
        "aud": audience,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "roles": ["USER"],
        "permissions": ["chat:send", "chat:read_history"],
        "jti": f"jti-{user_id}",
    }
    return jwt.encode(payload, secret, algorithm="HS256")
