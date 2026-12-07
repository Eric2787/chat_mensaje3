"""Pruebas de integracion HTTP sobre todos los endpoints de dominio de DATABASE_SERVICE_P1."""

from __future__ import annotations

import hashlib
import unittest
from datetime import UTC, datetime, timedelta

from tests.conftest import build_test_app, make_service_headers, request_app


class TestDatabaseRoutesIntegration(unittest.TestCase):
    """Ejercita el flujo completo REST de usuarios, auth, conversaciones, mensajes y auditoria."""

    def setUp(self) -> None:
        """Inicializa app aislada con backend memory."""
        self.app, self.priv_pem, _ = build_test_app(service_auth_required=True)

    def test_health_and_metrics(self) -> None:
        """Verifica /health/live, /health/ready y /metrics."""
        live = request_app(self.app, "GET", "/health/live")
        ready = request_app(self.app, "GET", "/health/ready")
        metrics = request_app(self.app, "GET", "/metrics")
        self.assertEqual(live.status_code, 200)
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(metrics.status_code, 200)
        self.assertIn("http_requests_total", metrics.text)

    def test_end_to_end_domain_flow(self) -> None:
        """Prueba usuarios, rutas ordenadas (/search, /by-username), contactos, auth, chat y claves."""
        u1 = request_app(
            self.app,
            "POST",
            "/internal/v1/db/users",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "user_id": "user-1",
                "username": "alice_p1",
                "display_name": "Alice P1",
                "email": "alice@p1.local",
                "bio": "Security",
            },
        )
        self.assertEqual(u1.status_code, 201)

        u2 = request_app(
            self.app,
            "POST",
            "/internal/v1/db/users",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "user_id": "user-2",
                "username": "bob_p1",
                "display_name": "Bob P1",
                "email": "bob@p1.local",
            },
        )
        self.assertEqual(u2.status_code, 201)

        search_resp = request_app(
            self.app,
            "GET",
            "/internal/v1/db/users/search",
            headers=make_service_headers(self.priv_pem),
            query_params={"q": "alice"},
        )
        self.assertEqual(search_resp.status_code, 200)
        self.assertEqual(len(search_resp.json()), 1)

        by_username = request_app(
            self.app,
            "GET",
            "/internal/v1/db/users/by-username/alice_p1",
            headers=make_service_headers(self.priv_pem),
        )
        self.assertEqual(by_username.status_code, 200)
        self.assertEqual(by_username.json()["user_id"], "user-1")

        # Contactos y bloqueos
        contact = request_app(
            self.app,
            "POST",
            "/internal/v1/db/contacts",
            headers=make_service_headers(self.priv_pem),
            json_body={"owner_user_id": "user-1", "contact_user_id": "user-2", "alias_name": "Bobby"},
        )
        self.assertEqual(contact.status_code, 201)

        block = request_app(
            self.app,
            "POST",
            "/internal/v1/db/blocks",
            headers=make_service_headers(self.priv_pem),
            json_body={"blocker_user_id": "user-1", "blocked_user_id": "user-2", "reason": "test"},
        )
        self.assertEqual(block.status_code, 201)

        check = request_app(
            self.app,
            "GET",
            "/internal/v1/db/blocks/check/user-2/user-1",
            headers=make_service_headers(self.priv_pem),
        )
        self.assertEqual(check.status_code, 200)
        self.assertTrue(check.json()["is_blocked"])

        # Auth: credenciales, sesion y refresh token
        cred = request_app(
            self.app,
            "POST",
            "/internal/v1/db/auth/credentials",
            headers=make_service_headers(self.priv_pem, issuer="AUTH_SERVICE_P1"),
            json_body={
                "user_id": "user-1",
                "password_hash": "$argon2id$v=19$m=65536,t=3,p=4$test$hashvalue",
                "role_name": "USER",
            },
        )
        self.assertEqual(cred.status_code, 201)

        sess = request_app(
            self.app,
            "POST",
            "/internal/v1/db/auth/sessions",
            headers=make_service_headers(self.priv_pem, issuer="AUTH_SERVICE_P1"),
            json_body={
                "session_id": "sess-1",
                "user_id": "user-1",
                "token_family_id": "fam-1",
                "source_ip": "127.0.0.1",
                "expires_at_utc": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            },
        )
        self.assertEqual(sess.status_code, 201)

        token_hash = hashlib.sha256(b"refresh-sample-token").hexdigest()
        rt = request_app(
            self.app,
            "POST",
            "/internal/v1/db/auth/refresh-tokens",
            headers=make_service_headers(self.priv_pem, issuer="AUTH_SERVICE_P1"),
            json_body={
                "token_id": "rt-1",
                "session_id": "sess-1",
                "user_id": "user-1",
                "token_family_id": "fam-1",
                "token_hash_sha256": token_hash,
                "expires_at_utc": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
            },
        )
        self.assertEqual(rt.status_code, 201)

        # Conversacion y mensaje idempotente
        conv = request_app(
            self.app,
            "POST",
            "/internal/v1/db/conversations",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "conversation_id": "conv-1",
                "conversation_type": "DIRECT",
                "created_by": "user-1",
                "participant_ids": ["user-2"],
            },
        )
        self.assertEqual(conv.status_code, 201)

        msg1 = request_app(
            self.app,
            "POST",
            "/internal/v1/db/messages",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "message_id": "msg-1",
                "client_message_id": "client-msg-001",
                "conversation_id": "conv-1",
                "sender_id": "user-1",
                "encrypted_payload": "{\"ciphertext_b64\":\"abc\"}",
                "encryption_key_version": "v1",
                "created_at_utc": datetime.now(UTC).isoformat(),
                "correlation_id": "corr-1",
                "payload_size_bytes": 24,
            },
        )
        self.assertEqual(msg1.status_code, 201)

        msg2 = request_app(
            self.app,
            "POST",
            "/internal/v1/db/messages",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "message_id": "msg-999",
                "client_message_id": "client-msg-001",
                "conversation_id": "conv-1",
                "sender_id": "user-1",
                "encrypted_payload": "{\"ciphertext_b64\":\"abc\"}",
                "encryption_key_version": "v1",
                "created_at_utc": datetime.now(UTC).isoformat(),
                "correlation_id": "corr-2",
                "payload_size_bytes": 24,
            },
        )
        self.assertEqual(msg2.status_code, 200)
        self.assertTrue(msg2.json()["idempotent_replay"])
        self.assertEqual(msg2.json()["message_id"], "msg-1")

        # Rotacion de metadatos de cifrado
        rot = request_app(
            self.app,
            "POST",
            "/internal/v1/db/encryption/keys/rotate",
            headers=make_service_headers(self.priv_pem),
            json_body={"new_key_version": "v2"},
        )
        self.assertEqual(rot.status_code, 201)
        keys = request_app(
            self.app,
            "GET",
            "/internal/v1/db/encryption/keys",
            headers=make_service_headers(self.priv_pem),
        )
        self.assertEqual(keys.status_code, 200)
        v1_statuses = {k["status"] for k in keys.json() if k["key_version"] == "v1"}
        self.assertEqual(v1_statuses, {"DECRYPT_ONLY"})


if __name__ == "__main__":
    unittest.main()
