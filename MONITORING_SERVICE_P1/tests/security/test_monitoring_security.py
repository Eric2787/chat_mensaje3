"""Pruebas de seguridad de configuracion, TLS estricto y cabeceras HTTP."""

from __future__ import annotations

import ssl
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.main import create_app
from app.services.poller import build_monitoring_ssl_context
from app.settings import Settings


def test_settings_rejects_wildcard_cors_and_placeholder_secret(tmp_path: Path) -> None:
    """Valida que Settings impida CORS '*' y placeholders de secretos."""
    with pytest.raises(ValidationError):
        Settings(
            LOG_DIR=tmp_path / "logs",
            SERVICE_TOKEN_SHARED_SECRET=SecretStr("CHANGE_ME_BAD_SECRET_VALUE_1234567890"),
            SERVICE_TARGETS={"GATEWAY": "https://gateway.local:8000"},
            CORS_ALLOWED_ORIGINS=["*"],
        )


def test_ssl_context_enforces_certificate_verification() -> None:
    """Confirma verificacion TLS obligatoria con check_hostname y CERT_REQUIRED."""
    ctx = build_monitoring_ssl_context(None)
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_2


def test_security_headers_and_normalized_404(monitoring_settings: Settings) -> None:
    """Valida cabeceras defensivas y formato de error normalizado en ruta inexistente."""
    mock_client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"status": "alive"}))
    )
    app = create_app(
        monitoring_settings,
        http_client=mock_client,
        start_background_poller=False,
    )
    with TestClient(app) as client:
        resp = client.get("/ruta/inexistente")
        assert resp.status_code == 404
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert resp.headers["X-Frame-Options"] == "DENY"
        assert resp.headers["Cache-Control"] == "no-store"
        body = resp.json()
        assert set(body["error"].keys()) == {"code", "message", "correlation_id", "details"}
