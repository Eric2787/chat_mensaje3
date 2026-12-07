"""Pruebas de seguridad: anti-IDOR, cursor adulterado y JWT invalido."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_test_jwt


def test_invalid_cursor_and_expired_jwt_normalized_errors(test_settings, test_jwt_secret) -> None:
    """Verifica rechazo normalizado ante cursor alterado y JWT expirado."""
    app = create_app(test_settings)
    with TestClient(app) as client:
        expired_token = make_test_jwt("user-1", test_jwt_secret, expired=True)
        resp_unauth = client.get(
            "/api/v1/history/conversations",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        assert resp_unauth.status_code == 401
        assert resp_unauth.json()["error"]["code"] == "UNAUTHORIZED"

        valid_token = make_test_jwt("user-1", test_jwt_secret)
        resp_cursor = client.get(
            "/api/v1/history/conversations/conv-1/messages?cursor=tampered.cursor",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert resp_cursor.status_code == 400
        assert resp_cursor.json()["error"]["code"] == "INVALID_CURSOR"
