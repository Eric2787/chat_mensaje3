"""Pruebas unitarias de Settings para DATABASE_SERVICE_P1."""

from __future__ import annotations

import json
import unittest

from pydantic import ValidationError

from tests.conftest import generate_ephemeral_rsa_pair
from settings import Settings


class TestDatabaseSettings(unittest.TestCase):
    """Valida reglas estrictas de configuracion."""

    def test_oracle_backend_requires_credentials(self) -> None:
        """Debe fallar si DB_BACKEND=oracle y faltan credenciales."""
        _, pub_pem = generate_ephemeral_rsa_pair()
        with self.assertRaises(ValidationError):
            Settings(
                db_backend="oracle",
                service_auth_required=True,
                service_auth_public_keys_json=json.dumps({"CHAT_SERVICE_P1": pub_pem}),
            )

    def test_cors_wildcard_is_rejected(self) -> None:
        """Debe rechazar comodines en CORS_ALLOWED_ORIGINS."""
        _, pub_pem = generate_ephemeral_rsa_pair()
        with self.assertRaises(ValidationError):
            Settings(
                db_backend="memory",
                cors_allowed_origins="*",
                service_auth_required=True,
                service_auth_public_keys_json=json.dumps({"CHAT_SERVICE_P1": pub_pem}),
            )

    def test_memory_backend_valid_settings(self) -> None:
        """Debe permitir DB_BACKEND=memory con configuracion valida."""
        _, pub_pem = generate_ephemeral_rsa_pair()
        cfg = Settings(
            db_backend="memory",
            service_auth_required=True,
            service_auth_public_keys_json=json.dumps({"CHAT_SERVICE_P1": pub_pem}),
        )
        self.assertEqual(cfg.port, 8007)
        self.assertEqual(cfg.db_backend, "memory")


if __name__ == "__main__":
    unittest.main()
