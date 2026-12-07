"""Pruebas de seguridad: manipulacion GCM, anti-replay S2S y metricas de fallo."""

from __future__ import annotations

import base64
import unittest

from app.security.service_auth import sign_service_token
from tests.conftest import build_test_app, make_service_headers, request_app


class TestEncryptionSecurity(unittest.TestCase):
    """Valida deteccion de manipulacion criptografica y autenticacion S2S."""

    def setUp(self) -> None:
        """Inicializa app segura."""
        self.app, self.priv_pem, _ = build_test_app(service_auth_required=True)

    def test_tampered_ciphertext_returns_422_and_increments_metric(self) -> None:
        """Alterar un bit del ciphertext debe retornar 422 CRYPTO_TAMPER_DETECTED."""
        enc = request_app(
            self.app,
            "POST",
            "/internal/v1/encryption/encrypt",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "plaintext": "contenido confidencial",
                "purpose": "message_payload",
                "conversation_id": "c-1",
                "sender_id": "u-1",
            },
        )
        envelope = enc.json()
        raw_ct = bytearray(base64.b64decode(envelope["ciphertext_b64"]))
        raw_ct[0] ^= 0xFF
        tampered_b64 = base64.b64encode(bytes(raw_ct)).decode("ascii")

        dec = request_app(
            self.app,
            "POST",
            "/internal/v1/encryption/decrypt",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "ciphertext_b64": tampered_b64,
                "nonce_b64": envelope["nonce_b64"],
                "key_version": envelope["key_version"],
                "purpose": "message_payload",
                "conversation_id": "c-1",
                "sender_id": "u-1",
            },
        )
        self.assertEqual(dec.status_code, 422)
        self.assertEqual(dec.json()["error"]["code"], "CRYPTO_TAMPER_DETECTED")

        metrics = request_app(self.app, "GET", "/metrics")
        self.assertIn("encryption_failures_total", metrics.text)

    def test_service_auth_replay_rejected(self) -> None:
        """Reutilizar X-Service-Token debe retornar 401 SERVICE_TOKEN_REPLAY."""
        token = sign_service_token(
            private_key_pem=self.priv_pem,
            issuer="CHAT_SERVICE_P1",
            audience="ENCRYPTION_SERVICE_P1",
            jti="fixed-enc-jti-001",
        )
        first = request_app(
            self.app,
            "GET",
            "/internal/v1/encryption/keys",
            headers={"X-Service-Token": token},
        )
        second = request_app(
            self.app,
            "GET",
            "/internal/v1/encryption/keys",
            headers={"X-Service-Token": token},
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 401)
        self.assertEqual(second.json()["error"]["code"], "SERVICE_TOKEN_REPLAY")


if __name__ == "__main__":
    unittest.main()
