"""Pruebas de seguridad: RS256 S2S auth, anti-replay, ausencia de SQL crudo y error normalizado."""

from __future__ import annotations

import unittest

from app.security.service_auth import sign_service_token
from tests.conftest import build_test_app, make_service_headers, request_app


class TestDatabaseSecurity(unittest.TestCase):
    """Valida controles de seguridad de DATABASE_SERVICE_P1."""

    def setUp(self) -> None:
        """Inicializa app con autenticacion S2S obligatoria."""
        self.app, self.priv_pem, _ = build_test_app(service_auth_required=True)

    def test_missing_service_token_returns_normalized_401(self) -> None:
        """Debe rechazar peticiones sin X-Service-Token con formato de error normalizado."""
        resp = request_app(self.app, "GET", "/internal/v1/db/users/search")
        self.assertEqual(resp.status_code, 401)
        body = resp.json()
        self.assertIn("error", body)
        self.assertEqual(body["error"]["code"], "SERVICE_TOKEN_MISSING")
        self.assertIn("correlation_id", body["error"])

    def test_jti_replay_is_rejected(self) -> None:
        """Reutilizar el mismo X-Service-Token (mismo jti) debe fallar con 401."""
        token = sign_service_token(
            private_key_pem=self.priv_pem,
            issuer="CHAT_SERVICE_P1",
            audience="DATABASE_SERVICE_P1",
            jti="fixed-jti-replay-test",
        )
        headers = {"X-Service-Token": token}
        first = request_app(self.app, "GET", "/internal/v1/db/users/search", headers=headers)
        second = request_app(self.app, "GET", "/internal/v1/db/users/search", headers=headers)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 401)
        self.assertEqual(second.json()["error"]["code"], "SERVICE_TOKEN_REPLAY")

    def test_forbidden_raw_sql_endpoints_do_not_exist(self) -> None:
        """Verifica que no existan endpoints peligrosos como /execute-sql o /raw-query."""
        headers = make_service_headers(self.priv_pem)
        for path in ("/execute-sql", "/raw-query", "/run-command", "/execute-script"):
            resp = request_app(self.app, "POST", path, headers=headers, json_body={})
            self.assertEqual(resp.status_code, 404)


if __name__ == "__main__":
    unittest.main()
