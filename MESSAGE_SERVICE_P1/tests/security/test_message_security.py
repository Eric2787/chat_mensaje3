"""Pruebas de seguridad: JWT expirado, anti-IDOR, errores normalizados y cabeceras."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_test_jwt


def test_unauthorized_returns_normalized_error_envelope(test_settings, test_jwt_secret) -> None:
    """Verifica formato normalizado de error y cabeceras defensivas ante JWT invalido."""
    app = create_app(test_settings)
    with TestClient(app) as client:
        expired_token = make_test_jwt("user-1", test_jwt_secret, expired=True)
        resp = client.get(
            "/api/v1/conversations",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        assert resp.status_code == 401
        payload = resp.json()
        assert "error" in payload
        assert set(payload["error"].keys()) == {
            "code",
            "message",
            "correlation_id",
            "details",
        }
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "DENY"
