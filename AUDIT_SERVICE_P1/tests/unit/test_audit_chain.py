"""Pruebas unitarias de cadena HMAC-SHA-256, sanitizador y Settings."""

from __future__ import annotations

import json
import unittest
from datetime import UTC, datetime

from pydantic import ValidationError

from app.domain.entities.audit_event import AuditEventEntity
from app.domain.exceptions.audit_exceptions import SensitiveAuditDataError
from app.security.audit_chain import GENESIS_HASH, AuditHashChain
from app.security.sanitizer import validate_no_sensitive_audit_content
from settings import Settings
from tests.conftest import generate_ephemeral_hmac_secret, generate_ephemeral_rsa_pair


class TestAuditChainAndSanitizer(unittest.TestCase):
    """Valida reglas de configuracion, cadena HMAC y rechazo de secretos."""

    def test_settings_rejects_placeholder_or_short_hmac_key(self) -> None:
        """Debe rechazar AUDIT_HMAC_KEY corta o con marcador CHANGE_ME."""
        _, pub_pem = generate_ephemeral_rsa_pair()
        keys_json = json.dumps({"AUTH_SERVICE_P1": pub_pem})
        with self.assertRaises(ValidationError):
            Settings(
                audit_hmac_key="short",
                audit_storage_backend="memory",
                service_auth_public_keys_json=keys_json,
            )
        with self.assertRaises(ValidationError):
            Settings(
                audit_hmac_key="CHANGE_ME_AUDIT_HMAC_KEY_1234567890123456",
                audit_storage_backend="memory",
                service_auth_public_keys_json=keys_json,
            )

    def test_hmac_chain_verification_detects_tampering(self) -> None:
        """Verifica validacion de cadena y deteccion exacta del primer evento alterado."""
        chain = AuditHashChain(generate_ephemeral_hmac_secret())
        now = datetime.now(UTC)
        h1 = chain.compute_event_hash(
            event_id="ev-1",
            timestamp_utc=now,
            service_name="AUTH_SERVICE_P1",
            service_instance_id="auth-1",
            actor_id="u-1",
            actor_type="USER",
            action="USER_LOGIN",
            resource_type="SESSION",
            resource_id="sess-1",
            source_ip="127.0.0.1",
            result="SUCCESS",
            correlation_id="corr-1",
            previous_hash=GENESIS_HASH,
            metadata={"attempt": 1},
        )
        ev1 = AuditEventEntity(
            sequence_no=1,
            event_id="ev-1",
            timestamp_utc=now,
            service_name="AUTH_SERVICE_P1",
            service_instance_id="auth-1",
            actor_id="u-1",
            actor_type="USER",
            action="USER_LOGIN",
            resource_type="SESSION",
            resource_id="sess-1",
            source_ip="127.0.0.1",
            result="SUCCESS",
            correlation_id="corr-1",
            previous_hash=GENESIS_HASH,
            event_hash=h1,
            metadata={"attempt": 1},
        )
        valid_report = chain.verify_chain([ev1])
        self.assertTrue(valid_report.valid)
        self.assertEqual(valid_report.status, "VALID")

        ev1.actor_id = "attacker"
        tampered_report = chain.verify_chain([ev1])
        self.assertFalse(tampered_report.valid)
        self.assertEqual(tampered_report.status, "COMPROMISED")
        self.assertEqual(tampered_report.first_tampered_event_id, "ev-1")

    def test_sanitizer_rejects_forbidden_sensitive_keys(self) -> None:
        """Debe rechazar metadatos con password, token o plaintext."""
        with self.assertRaises(SensitiveAuditDataError):
            validate_no_sensitive_audit_content(
                metadata={"user_password": "sensitive-value"},
                action="LOGIN",
                resource_id="res-1",
            )


if __name__ == "__main__":
    unittest.main()
