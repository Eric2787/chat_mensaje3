"""Pruebas unitarias del InMemoryDatabaseBackend."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime, timedelta

from app.domain.exceptions.db_exceptions import (
    DomainConstraintError,
    DuplicateResourceError,
)
from app.infrastructure.repositories.in_memory_backend import InMemoryDatabaseBackend


class TestInMemoryDatabaseBackend(unittest.TestCase):
    """Verifica reglas de integridad del backend en memoria."""

    def setUp(self) -> None:
        """Crea instancia limpia por prueba."""
        self.repo = InMemoryDatabaseBackend()

    def test_user_uniqueness_and_search(self) -> None:
        """Valida unicidad de username/email y busqueda."""
        self.repo.create_user(
            user_id="u-1",
            username="alice",
            display_name="Alice Vance",
            email="alice@example.com",
            bio="Hola",
            privacy_searchable=True,
            privacy_show_status=True,
        )
        with self.assertRaises(DuplicateResourceError):
            self.repo.create_user(
                user_id="u-2",
                username="alice",
                display_name="Alice Two",
                email="alice2@example.com",
                bio=None,
                privacy_searchable=True,
                privacy_show_status=True,
            )
        results = self.repo.search_users("ali", limit=10, offset=0)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].user_id, "u-1")

    def test_message_idempotency(self) -> None:
        """El mismo (conversation_id, sender_id, client_message_id) retorna el mensaje existente."""
        self.repo.create_user(
            user_id="u-1",
            username="alice",
            display_name="Alice",
            email="a@example.com",
            bio=None,
            privacy_searchable=True,
            privacy_show_status=True,
        )
        self.repo.create_user(
            user_id="u-2",
            username="bob",
            display_name="Bob",
            email="b@example.com",
            bio=None,
            privacy_searchable=True,
            privacy_show_status=True,
        )
        self.repo.create_conversation(
            conversation_id="conv-1",
            conversation_type="DIRECT",
            title=None,
            created_by="u-1",
            retention_days=365,
            participant_ids=["u-2"],
        )
        now = datetime.now(UTC)
        first = self.repo.create_message_idempotent(
            message_id="msg-1",
            client_message_id="cli-1",
            conversation_id="conv-1",
            sender_id="u-1",
            encrypted_payload="cipher-v1",
            encryption_key_version="v1",
            created_at_utc=now,
            correlation_id="corr-1",
            payload_size_bytes=12,
        )
        second = self.repo.create_message_idempotent(
            message_id="msg-2",
            client_message_id="cli-1",
            conversation_id="conv-1",
            sender_id="u-1",
            encrypted_payload="cipher-v1",
            encryption_key_version="v1",
            created_at_utc=now + timedelta(seconds=1),
            correlation_id="corr-2",
            payload_size_bytes=12,
        )
        self.assertFalse(first.idempotent_replay)
        self.assertTrue(second.idempotent_replay)
        self.assertEqual(second.message_id, "msg-1")

    def test_self_block_forbidden(self) -> None:
        """No permite autobloqueo."""
        with self.assertRaises(DomainConstraintError):
            self.repo.add_block("u-1", "u-1", "invalid")


if __name__ == "__main__":
    unittest.main()
