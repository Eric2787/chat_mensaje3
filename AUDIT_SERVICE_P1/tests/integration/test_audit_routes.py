"""Pruebas de integracion HTTP para /api/v1/audit/events y /api/v1/audit/integrity."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime

from app.security.audit_chain import GENESIS_HASH
from tests.conftest import build_test_app, make_service_headers, request_app


class TestAuditIntegration(unittest.TestCase):
    """Ejercita ingesta encadenada, consulta filtrada e integridad completa."""

    def setUp(self) -> None:
        """Inicializa app aislada."""
        self.app, self.priv_pem, _ = build_test_app(service_auth_required=True)

    def test_ingest_query_and_verify_integrity(self) -> None:
        """Verifica enlace previous_hash -> event_hash y reporte VALID."""
        live = request_app(self.app, "GET", "/health/live")
        ready = request_app(self.app, "GET", "/health/ready")
        self.assertEqual(live.status_code, 200)
        self.assertEqual(ready.status_code, 200)

        ev1 = request_app(
            self.app,
            "POST",
            "/api/v1/audit/events",
            headers=make_service_headers(self.priv_pem),
            json_body={
                "event_id": "evt-001",
                "timestamp_utc": datetime.now(UTC).isoformat(),
                "service_name": "AUTH_SERVICE_P1",
                "service_instance_id": "auth-p1-01",
                "actor_id": "user-1",
                "actor_type": "USER",
                "action": "AUTH_LOGIN",
                "resource_type": "SESSION",
                "resource_id": "sess-1",
                "source_ip": "127.0.0.1",
                "result": "SUCCESS",
                "correlation_id": "corr-100",
                "metadata": {"mfa": "none"},
            },
        )
        self.assertEqual(ev1.status_code, 201)
        body1 = ev1.json()
        self.assertEqual(body1["previous_hash"], GENESIS_HASH)

        ev2 = request_app(
            self.app,
            "POST",
            "/api/v1/audit/events",
            headers=make_service_headers(self.priv_pem, issuer="CHAT_SERVICE_P1"),
            json_body={
                "event_id": "evt-002",
                "timestamp_utc": datetime.now(UTC).isoformat(),
                "service_name": "CHAT_SERVICE_P1",
                "service_instance_id": "chat-p1-01",
                "actor_id": "user-1",
                "actor_type": "USER",
                "action": "MESSAGE_SENT",
                "resource_type": "CONVERSATION",
                "resource_id": "conv-1",
                "source_ip": "127.0.0.1",
                "result": "SUCCESS",
                "correlation_id": "corr-101",
                "metadata": {"key_version": "v1"},
            },
        )
        self.assertEqual(ev2.status_code, 201)
        body2 = ev2.json()
        self.assertEqual(body2["previous_hash"], body1["event_hash"])

        events_resp = request_app(
            self.app,
            "GET",
            "/api/v1/audit/events",
            headers=make_service_headers(self.priv_pem),
            query_params={"service_name": "CHAT_SERVICE_P1"},
        )
        self.assertEqual(events_resp.status_code, 200)
        self.assertEqual(len(events_resp.json()), 1)

        integrity_resp = request_app(
            self.app,
            "GET",
            "/api/v1/audit/integrity",
            headers=make_service_headers(self.priv_pem),
        )
        self.assertEqual(integrity_resp.status_code, 200)
        report = integrity_resp.json()
        self.assertTrue(report["valid"])
        self.assertEqual(report["status"], "VALID")
        self.assertEqual(report["verified_events"], 2)


if __name__ == "__main__":
    unittest.main()
