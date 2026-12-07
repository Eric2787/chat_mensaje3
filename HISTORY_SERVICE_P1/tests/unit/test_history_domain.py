"""Pruebas unitarias de cursor opaco, retencion, anti-IDOR y descifrado con AAD."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.application.queries import GetConversationMessagesQuery
from app.application.services.history_service import HistoryApplicationService
from app.domain.entities import Conversation, EncryptedHistoryMessage, Participant
from app.domain.exceptions import (
    ForbiddenConversationAccessError,
    InvalidCursorError,
)
from app.domain.repositories import HistoryRepository
from app.domain.value_objects import (
    ConversationType,
    CursorPosition,
    MessageStatus,
    ParticipantRole,
    build_message_aad,
)
from app.infrastructure.logging.logger import mask_sensitive_value
from app.utils.cursor import CursorCodec


class InMemoryHistoryRepo(HistoryRepository):
    """Repositorio de historial en memoria para pruebas unitarias."""

    def __init__(
        self,
        conversations: dict[str, Conversation],
        messages: list[EncryptedHistoryMessage],
    ) -> None:
        """Almacena conversaciones y mensajes cifrados simulados."""
        self._conversations = conversations
        self._messages = sorted(
            messages,
            key=lambda m: (m.created_at, m.message_id),
            reverse=True,
        )

    async def list_user_conversations(
        self, user_id: str, limit: int, offset: int, correlation_id: str
    ) -> list[Conversation]:
        """Lista conversaciones en las que participa user_id."""
        matched = [
            c
            for c in self._conversations.values()
            if any(p.user_id == user_id and p.is_active for p in c.participants)
        ]
        return matched[offset : offset + limit]

    async def get_conversation(
        self, conversation_id: str, correlation_id: str
    ) -> Conversation | None:
        """Obtiene conversacion por ID."""
        return self._conversations.get(conversation_id)

    async def query_conversation_messages(
        self,
        *,
        conversation_id: str,
        from_utc: datetime | None,
        to_utc: datetime | None,
        cursor: CursorPosition | None,
        limit: int,
        correlation_id: str,
    ) -> list[EncryptedHistoryMessage]:
        """Filtra mensajes por rango y cursor keyset descendente."""
        results: list[EncryptedHistoryMessage] = []
        for msg in self._messages:
            if msg.conversation_id != conversation_id:
                continue
            if from_utc is not None and msg.created_at < from_utc:
                continue
            if to_utc is not None and msg.created_at > to_utc:
                continue
            if cursor is not None and (msg.created_at, msg.message_id) >= (
                cursor.created_at,
                cursor.message_id,
            ):
                continue
            results.append(msg)
            if len(results) >= limit:
                break
        return results


class StubEncryptionDecryptClient:
    """Stub de ENCRYPTION_SERVICE_P1 verificando coincidencia exacta de AAD."""

    def __init__(self) -> None:
        """Almacena los AAD recibidos para validacion en pruebas."""
        self.received_aads: list[str] = []

    async def decrypt_message_payload(
        self,
        *,
        encrypted_payload: str,
        encryption_key_version: str,
        conversation_id: str,
        sender_id: str,
        correlation_id: str,
    ) -> str:
        """Verifica AAD canonico y retorna texto descifrado simulado."""
        expected_aad = build_message_aad(conversation_id, sender_id, encryption_key_version)
        self.received_aads.append(expected_aad)
        return f"decrypted:{encrypted_payload}"


class StubAuditClient:
    """Stub de AUDIT_SERVICE_P1 para pruebas unitarias."""

    def __init__(self) -> None:
        """Almacena eventos emitidos."""
        self.events: list[dict[str, object]] = []

    async def record_event(self, **kwargs: object) -> None:
        """Registra evento."""
        self.events.append(kwargs)


def test_cursor_codec_roundtrip_and_tamper_detection() -> None:
    """Verifica codificacion Base64 URL-safe y rechazo HMAC ante alteracion."""
    codec = CursorCodec("cursor-hmac-secret-for-unit-testing-32")
    now = datetime.now(tz=UTC)
    pos = CursorPosition(created_at=now, message_id="msg-123")
    encoded = codec.encode(pos)
    decoded = codec.decode(encoded)
    assert decoded.message_id == "msg-123"
    assert decoded.created_at == now

    tampered = encoded[:-2] + ("AA" if not encoded.endswith("AA") else "BB")
    with pytest.raises(InvalidCursorError):
        codec.decode(tampered)


async def test_retention_policy_cursor_pagination_and_anti_idor(test_settings) -> None:
    """Verifica retencion, cursor, descifrado AAD y bloqueo 403 anti-IDOR."""
    now = datetime.now(tz=UTC)
    conv = Conversation(
        conversation_id="conv-h1",
        conversation_type=ConversationType.DIRECT,
        created_by="user-a",
        title=None,
        retention_days=30,
        created_at_utc=now - timedelta(days=60),
        updated_at_utc=now,
        participants=[
            Participant("conv-h1", "user-a", ParticipantRole.OWNER, True),
            Participant("conv-h1", "user-b", ParticipantRole.MEMBER, True),
        ],
    )
    messages = [
        EncryptedHistoryMessage(
            message_id="msg-3",
            client_message_id="c-3",
            conversation_id="conv-h1",
            sender_id="user-a",
            encrypted_payload="enc-3",
            encryption_key_version="v1",
            created_at=now - timedelta(hours=1),
            server_received_at=now - timedelta(hours=1),
            status=MessageStatus.SENT,
            correlation_id="corr-3",
        ),
        EncryptedHistoryMessage(
            message_id="msg-2",
            client_message_id="c-2",
            conversation_id="conv-h1",
            sender_id="user-b",
            encrypted_payload="enc-2",
            encryption_key_version="v1",
            created_at=now - timedelta(hours=2),
            server_received_at=now - timedelta(hours=2),
            status=MessageStatus.DELIVERED,
            correlation_id="corr-2",
        ),
        EncryptedHistoryMessage(
            message_id="msg-expired",
            client_message_id="c-old",
            conversation_id="conv-h1",
            sender_id="user-a",
            encrypted_payload="enc-old",
            encryption_key_version="v1",
            created_at=now - timedelta(days=45),
            server_received_at=now - timedelta(days=45),
            status=MessageStatus.READ,
            correlation_id="corr-old",
        ),
    ]

    enc_stub = StubEncryptionDecryptClient()
    audit_stub = StubAuditClient()
    codec = CursorCodec(test_settings.cursor_hmac_secret.get_secret_value())
    service = HistoryApplicationService(
        history_repo=InMemoryHistoryRepo({"conv-h1": conv}, messages),
        encryption_client=enc_stub,  # type: ignore[arg-type]
        audit_client=audit_stub,  # type: ignore[arg-type]
        cursor_codec=codec,
        settings=test_settings,
    )

    page1 = await service.get_conversation_messages(
        GetConversationMessagesQuery(
            conversation_id="conv-h1",
            user_id="user-a",
            from_utc=None,
            to_utc=None,
            cursor=None,
            limit=1,
            correlation_id="corr-p1",
            source_ip="127.0.0.1",
        )
    )
    assert len(page1.messages) == 1
    assert page1.messages[0].message_id == "msg-3"
    assert page1.messages[0].content == "decrypted:enc-3"
    assert page1.has_more is True
    assert page1.next_cursor is not None

    page2 = await service.get_conversation_messages(
        GetConversationMessagesQuery(
            conversation_id="conv-h1",
            user_id="user-a",
            from_utc=None,
            to_utc=None,
            cursor=page1.next_cursor,
            limit=5,
            correlation_id="corr-p2",
            source_ip="127.0.0.1",
        )
    )
    assert len(page2.messages) == 1
    assert page2.messages[0].message_id == "msg-2"
    assert page2.has_more is False
    assert "conv-h1|user-a|v1|message_payload" in enc_stub.received_aads

    with pytest.raises(ForbiddenConversationAccessError):
        await service.get_conversation_messages(
            GetConversationMessagesQuery(
                conversation_id="conv-h1",
                user_id="user-intruder",
                from_utc=None,
                to_utc=None,
                cursor=None,
                limit=10,
                correlation_id="corr-idor",
                source_ip="127.0.0.1",
            )
        )


def test_history_log_masking() -> None:
    """Garantiza que contenido descifrado y payloads cifrados queden redactados."""
    masked = mask_sensitive_value(
        "details",
        {
            "content": "texto-confidencial",
            "encrypted_payload": "cipher-xyz",
            "cursor_hmac_secret": "super-secret",
            "conversation_id": "conv-h1",
        },
    )
    assert masked["content"] == "[REDACTED]"
    assert masked["encrypted_payload"] == "[REDACTED]"
    assert masked["cursor_hmac_secret"] == "[REDACTED]"
    assert masked["conversation_id"] == "conv-h1"
