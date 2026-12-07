"""Pruebas unitarias de Settings y CryptoEngine (HKDF + AES-GCM)."""

from __future__ import annotations

import base64
import json
import unittest

from pydantic import ValidationError

from app.domain.exceptions.crypto_exceptions import CryptoTamperError
from app.domain.value_objects.crypto_types import KeyPurpose
from app.infrastructure.database.key_store import KeyMetadataStore
from app.infrastructure.repositories.key_repository_impl import InMemoryKeyMetadataRepository
from app.security.crypto_engine import CryptoEngine
from settings import Settings
from tests.conftest import generate_ephemeral_master_secret, generate_ephemeral_rsa_pair


class TestEncryptionUnit(unittest.TestCase):
    """Valida HKDF, AES-GCM, nonces unicos y reglas de Settings."""

    def test_settings_rejects_short_or_placeholder_master_key(self) -> None:
        """Debe rechazar master key corta o con marcador de plantilla."""
        _, pub_pem = generate_ephemeral_rsa_pair()
        keys_json = json.dumps({"CHAT_SERVICE_P1": pub_pem})
        with self.assertRaises(ValidationError):
            Settings(
                encryption_master_key="short",
                service_auth_public_keys_json=keys_json,
            )
        with self.assertRaises(ValidationError):
            Settings(
                encryption_master_key="CHANGE_ME_123456789012345678901234567890",
                service_auth_public_keys_json=keys_json,
            )

    def test_hkdf_purpose_separation_and_unique_nonces(self) -> None:
        """Verifica claves distintas por proposito y nonces aleatorios de 12 bytes."""
        store = KeyMetadataStore("v1")
        repo = InMemoryKeyMetadataRepository(store)
        engine = CryptoEngine(
            master_key=generate_ephemeral_master_secret(),
            salt_prefix="unit-test-salt",
            key_repository=repo,
        )
        k_msg = engine.derive_key("v1", KeyPurpose.MESSAGE_PAYLOAD)
        k_aud = engine.derive_key("v1", KeyPurpose.AUDIT_METADATA)
        k_tok = engine.derive_key("v1", KeyPurpose.TOKEN_BINDING)
        self.assertEqual(len({k_msg, k_aud, k_tok}), 3)

        env1 = engine.encrypt(
            plaintext="hola mundo",
            purpose=KeyPurpose.MESSAGE_PAYLOAD,
            conversation_id="conv-1",
            sender_id="user-1",
        )
        env2 = engine.encrypt(
            plaintext="hola mundo",
            purpose=KeyPurpose.MESSAGE_PAYLOAD,
            conversation_id="conv-1",
            sender_id="user-1",
        )
        self.assertNotEqual(env1.nonce_b64, env2.nonce_b64)
        self.assertEqual(len(base64.b64decode(env1.nonce_b64)), 12)
        plain = engine.decrypt(
            ciphertext_b64=env1.ciphertext_b64,
            nonce_b64=env1.nonce_b64,
            key_version="v1",
            purpose=KeyPurpose.MESSAGE_PAYLOAD,
            conversation_id="conv-1",
            sender_id="user-1",
        )
        self.assertEqual(plain, "hola mundo")

    def test_tamper_detection_raises_crypto_tamper_error(self) -> None:
        """Verifica que alterar AAD o ciphertext dispare CryptoTamperError."""
        store = KeyMetadataStore("v1")
        repo = InMemoryKeyMetadataRepository(store)
        engine = CryptoEngine(
            master_key=generate_ephemeral_master_secret(),
            salt_prefix="unit-test-salt",
            key_repository=repo,
        )
        env = engine.encrypt(
            plaintext="secreto",
            purpose=KeyPurpose.MESSAGE_PAYLOAD,
            conversation_id="conv-1",
            sender_id="user-1",
        )
        with self.assertRaises(CryptoTamperError):
            engine.decrypt(
                ciphertext_b64=env.ciphertext_b64,
                nonce_b64=env.nonce_b64,
                key_version="v1",
                purpose=KeyPurpose.MESSAGE_PAYLOAD,
                conversation_id="conv-2",
                sender_id="user-1",
            )


if __name__ == "__main__":
    unittest.main()
