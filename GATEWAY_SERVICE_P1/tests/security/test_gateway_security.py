"""Pruebas de seguridad del API Gateway (JWT, RBAC, headers, limites, anti-spoofing)."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.main import create_app
from app.security.service_token import verify_service_token
from app.settings import Settings
from tests.conftest import sign_rs256_jwt


def test_settings_rejects_wildcard_cors_and_placeholder_secret(tmp_path: Path) -> None:
    """Confirma que Settings rechaza CORS '*' y placeholders de secretos."""
    with pytest.raises(ValidationError):
        Settings(
            LOG_DIR=tmp_path / "logs",
            JWT_PUBLIC_KEY_PEM="-----BEGIN PUBLIC KEY-----\nINVALID\n-----END PUBLIC KEY-----",
            SERVICE_TOKEN_SHARED_SECRET=SecretStr("CHANGE_ME_PLACEHOLDER_SECRET_1234567890"),
            AUTH_SERVICE_URL="https://auth.local:8001",
            USER_SERVICE_URL="https://user.local:8002",
            MESSAGE_SERVICE_URL="https://msg.local:8003",
            MESSAGE_WS_URL="wss://msg.local:8003/ws/chat",
            HISTORY_SERVICE_URL="https://hist.local:8004",
            AUDIT_SERVICE_URL="https://audit.local:8005",
            CORS_ALLOWED_ORIGINS=["*"],
        )


def test_gateway_security_controls_and_rbac(
    gateway_settings: Settings,
    rsa_keypair: tuple[rsa.RSAPrivateKey, str],
    gateway_secret: str,
) -> None:
    """Valida rechazo alg=none, RBAC auditoria, anti-spoofing, headers y payload 413."""
    private_key, _ = rsa_keypair
    captured_headers: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.clear()
        captured_headers.update(dict(request.headers))
        return httpx.Response(200, json={"ok": True})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app = create_app(gateway_settings, http_client=mock_client)

    with TestClient(app) as client:
        # 1. Sin token en ruta protegida -> 401 normalizado + cabeceras de seguridad
        resp_unauth = client.get("/api/v1/contacts")
        assert resp_unauth.status_code == 401
        body_unauth = resp_unauth.json()
        assert set(body_unauth["error"].keys()) == {"code", "message", "correlation_id", "details"}
        assert resp_unauth.headers["X-Content-Type-Options"] == "nosniff"
        assert resp_unauth.headers["X-Frame-Options"] == "DENY"
        assert resp_unauth.headers["Cache-Control"] == "no-store"
        assert "Strict-Transport-Security" in resp_unauth.headers
        assert "Content-Security-Policy" in resp_unauth.headers

        # 2. JWT con alg=none -> 401
        none_hdr = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode()
        none_pay = base64.urlsafe_b64encode(b'{"sub":"attacker"}').rstrip(b"=").decode()
        resp_none = client.get(
            "/api/v1/contacts",
            headers={"Authorization": f"Bearer {none_hdr}.{none_pay}.sig"},
        )
        assert resp_none.status_code == 401
        assert resp_none.json()["error"]["code"] == "INVALID_TOKEN_ALGORITHM"

        # 3. JWT expirado -> 401
        expired_jwt = sign_rs256_jwt(private_key, exp_offset=-60)
        resp_exp = client.get(
            "/api/v1/contacts",
            headers={"Authorization": f"Bearer {expired_jwt}"},
        )
        assert resp_exp.status_code == 401
        assert resp_exp.json()["error"]["code"] == "TOKEN_EXPIRED"

        # 4. RBAC /api/v1/audit/* rechaza rol USER con 403
        user_jwt = sign_rs256_jwt(private_key, sub="usr-user", role="USER")
        resp_audit_denied = client.get(
            "/api/v1/audit/events",
            headers={"Authorization": f"Bearer {user_jwt}"},
        )
        assert resp_audit_denied.status_code == 403
        assert resp_audit_denied.json()["error"]["code"] == "FORBIDDEN_INSUFFICIENT_ROLE"

        # 5. Anti-spoofing: X-Service-Token externo es reemplazado por token valido firmado
        auditor_jwt = sign_rs256_jwt(private_key, sub="usr-auditor", role="AUDITOR")
        resp_audit_ok = client.get(
            "/api/v1/audit/events",
            headers={
                "Authorization": f"Bearer {auditor_jwt}",
                "X-Service-Token": "spoofed-external-token",
                "X-Actor-ID": "spoofed-actor",
            },
        )
        assert resp_audit_ok.status_code == 200
        assert captured_headers["x-actor-id"] == "usr-auditor"
        verified = verify_service_token(
            captured_headers["x-service-token"],
            shared_secret=gateway_secret,
            expected_audience="AUDIT_SERVICE_P1",
        )
        assert verified["sub"] == "usr-auditor"

        # 6. Limite de tamano de peticion -> 413
        oversized = json.dumps({"data": "A" * 5000})
        resp_large = client.post(
            "/api/v1/auth/login",
            content=oversized,
            headers={"Content-Type": "application/json"},
        )
        assert resp_large.status_code == 413
        assert resp_large.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_gateway_ip_rate_limit(gateway_settings: Settings) -> None:
    """Verifica que exceder RATE_LIMIT_IP_MAX_REQUESTS devuelve HTTP 429."""
    cfg = gateway_settings.model_copy(update={"RATE_LIMIT_IP_MAX_REQUESTS": 2})
    mock_client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": True}))
    )
    app = create_app(cfg, http_client=mock_client)
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"u": "a"}).status_code == 200
        assert client.post("/api/v1/auth/login", json={"u": "a"}).status_code == 200
        limited = client.post("/api/v1/auth/login", json={"u": "a"})
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        assert "Retry-After" in limited.headers
