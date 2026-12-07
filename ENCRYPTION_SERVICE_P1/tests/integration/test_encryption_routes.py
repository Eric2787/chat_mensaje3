"""Pruebas de integracion HTTP para /internal/v1/encryption/* y observabilidad."""

from __future__ import annotations

import unittest

from tests.conftest import build_test_app, make_service_headers, request_app


class TestEncryptionIntegration(unittest.TestCase):
    """Ejercita cifrado, descifrado, rotacion y listado de metadatos."""

    def setUp(self) -> None:
        """Inicializa app de pruebas."""
        self.app, self.priv_pem, _ = build_test_app(service_auth_required=True)

    def test_encrypt_decrypt_rotate_flow(self) -> None:
        """Verifica ciclo completo con rotacion v1 -> v2 y descifrado retroactivo."""
        live = request_app(self.app, "GET", "/health/live")
        ready = request_app(self.app, "GET", "/health/ready")
        self.assertEqual(live.status_code, 200)
        self.assertEqual(ready.status_code, 200)

        enc_resp = request_app(
            self.app,
            "POST",
            "/internal/v1/encryption/encrypt",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "plaintext": "Mensaje cifrado en transito y reposo",
                "purpose": "message_payload",
                "conversation_id": "conv-100",
                "sender_id": "user-100",
            },
        )
        self.assertEqual(enc_resp.status_code, 200)
        envelope = enc_resp.json()
        self.assertEqual(envelope["key_version"], "v1")
        self.assertEqual(envelope["algorithm"], "AES-256-GCM")

        rot_resp = request_app(
            self.app,
            "POST",
            "/internal/v1/encryption/rotate",
            headers=make_service_headers(self.priv_pem),
            json_body={"new_key_version": "v2"},
        )
        self.assertEqual(rot_resp.status_code, 201)
        self.assertEqual(rot_resp.json()["active_key_version"], "v2")

        # El sobre cifrado con v1 debe seguir descifrandose (DECRYPT_ONLY)
        dec_resp = request_app(
            self.app,
            "POST",
            "/internal/v1/encryption/decrypt",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "ciphertext_b64": envelope["ciphertext_b64"],
                "nonce_b64": envelope["nonce_b64"],
                "key_version": "v1",
                "purpose": "message_payload",
                "conversation_id": "conv-100",
                "sender_id": "user-100",
            },
        )
        self.assertEqual(dec_resp.status_code, 200)
        self.assertEqual(dec_resp.json()["plaintext"], "Mensaje cifrado en transito y reposo")

        keys_resp = request_app(
            self.app,
            "GET",
            "/internal/v1/encryption/keys",
            headers=make_service_headers(self.priv_pem),
        )
        self.assertEqual(keys_resp.status_code, 200)
        statuses_v1 = {k["status"] for k in keys_resp.json() if k["key_version"] == "v1"}
        self.assertEqual(statuses_v1, {"DECRYPT_ONLY"})

        metrics = request_app(self.app, "GET", "/metrics")
        self.assertEqual(metrics.status_code, 200)
        self.assertIn("encryption_operations_total", metrics.text)


if __name__ == "__main__":
    unittest.main()
