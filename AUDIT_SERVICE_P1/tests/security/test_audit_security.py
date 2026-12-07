"""Pruebas de seguridad: rechazo de datos sensibles, deteccion de alteracion HMAC y anti-replay."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime

from app.domain.entities.audit_event import AuditEventEntity
from app.security.service_auth import sign_service_token
from tests.conftest import build_test_app, make_service_headers, request_app


class TestAuditSecurity(unittest.TestCase):
    """Valida controles de seguridad e integridad de AUDIT_SERVICE_P1."""

    def setUp(self) -> None:
        """Inicializa app con autenticacion S2S habilitada."""
        self.app, self.priv_pem, _ = build_test_app(service_auth_required=True)

    def test_sensitive_data_is_rejected_and_counted(self) -> None:
        """Rechaza eventos con secretos o contrasenias e incrementa audit_events_rejected_total."""
        resp = request_app(
            self.app,
            "POST",
            "/api/v1/audit/events",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "service_name": "AUTH_SERVICE_P1",
                "service_instance_id": "auth-1",
                "actor_id": "user-1",
                "actor_type": "USER",
                "action": "AUTH_LOGIN",
                "resource_type": "USER",
                "resource_id": "user-1",
                "source_ip": "127.0.0.1",
                "result": "FAILURE",
                "correlation_id": "corr-sec-1",
                "metadata": {"password": "leaked-value", "plaintext": "hello"},
            },
        )
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json()["error"]["code"], "AUDIT_SENSITIVE_DATA_REJECTED")

        metrics = request_app(self.app, "GET", "/metrics")
        self.assertIn("audit_events_rejected_total", metrics.text)

    def test_integrity_endpoint_detects_chain_tampering(self) -> None:
        """Alterar un registro almacenado debe reportar status COMPROMISED en /integrity."""
        ev1 = request_app(
            self.app,
            "POST",
            "/api/v1/audit/events",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "event_id": "evt-tamper-1",
                "timestamp_utc": datetime.now(UTC).isoformat(),
                "service_name": "AUTH_SERVICE_P1",
                "service_instance_id": "auth-1",
                "actor_id": "user-1",
                "actor_type": "USER",
                "action": "LOGIN",
                "resource_type": "SESSION",
                "resource_id": "s-1",
                "source_ip": "127.0.0.1",
                "result": "SUCCESS",
                "correlation_id": "corr-t-1",
                "metadata": {"ok": True},
            },
        )
        self.assertEqual(ev1.status_code, 201)

        store = self.app.state.audit_memory_store
        original = store.list_events()[0]
        tampered = AuditEventEntity(
            sequence_no=original.sequence_no,
            event_id=original.event_id,
            timestamp_utc=original.timestamp_utc,
            service_name=original.service_name,
            service_instance_id=original.service_instance_id,
            actor_id="evil-actor",
            actor_type=original.actor_type,
            action=original.action,
            resource_type=original.resource_type,
            resource_id=original.resource_id,
            source_ip=original.source_ip,
            result=original.result,
            correlation_id=original.correlation_id,
            previous_hash=original.previous_hash,
            event_hash=original.event_hash,
            metadata=original.metadata,
        )
        store.unsafe_replace_for_tamper_test(0, tampered)

        integrity = request_app(
            self.app,
            "GET",
            "/api/v1/audit/integrity",
            headers=make_service_headers(self.priv_pem),
        )
        self.assertEqual(integrity.status_code, 200)
        body = integrity.json()
        self.assertFalse(body["valid"])
        self.assertEqual(body["status"], "COMPROMISED")
        self.assertEqual(body["first_tampered_event_id"], "evt-tamper-1")

    def test_service_auth_replay_rejected(self) -> None:
        """Reutilizar X-Service-Token debe fallar con 401 SERVICE_TOKEN_REPLAY."""
        token = sign_service_token(
            private_key_pem=self.priv_pem,
            issuer="AUTH_SERVICE_P1",
            audience="AUDIT_SERVICE_P1",
            jti="fixed-aud-jti-001",
        )
        first = request_app(
            self.app,
            "GET",
            "/api/v1/audit/integrity",
            headers={"X-Service-Token": token},
        )
        second = request_app(
            self.app,
            "GET",
            "/api/v1/audit/integrity",
            headers={"X-Service-Token": token},
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 401)
        self.assertEqual(second.json()["error"]["code"], "SERVICE_TOKEN_REPLAY")


if __name__ == "__main__":
    unittest.main()
