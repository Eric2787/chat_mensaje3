"""Pruebas unitarias del dominio, circuitos, sanitizacion y casos de uso de MESSAGE_SERVICE_P1."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.application.commands import SendMessageCommand
from app.application.services.message_service import MessageApplicationService
from app.application.services.websocket_manager import WebSocketConnectionManager
from app.domain.entities import ChatMessage, Conversation, MessageDeliveryReceipt, Participant
from app.domain.exceptions import (
    ForbiddenConversationAccessError,
    MessageSizeExceededError,
    UpstreamServiceUnavailableError,
    UserBlockedError,
)
from app.domain.repositories import ConversationRepository, MessageRepository
from app.domain.value_objects import (
    ConversationType,
    DeliveryReceiptStatus,
    EncryptedMessageBlob,
    MessageStatus,
    ParticipantRole,
    build_message_aad,
)
from app.infrastructure.clients.circuit_breaker import AsyncCircuitBreaker, CircuitState
from app.infrastructure.logging.logger import mask_sensitive_value
from app.security.sanitizer import validate_and_sanitize_message_text


class InMemoryConversationRepo(ConversationRepository):
    """Repositorio en memoria para pruebas unitarias sin dependencias de red."""

    def __init__(self, conversations: dict[str, Conversation], blocked: set[tuple[str, str]]) -> None:
        """Almacena conversaciones y pares bloqueados."""
        self._conversations = conversations
        self._blocked = blocked

    async def create_conversation(
        self,
        conversation_id: str,
        conversation_type: ConversationType,
        created_by: str,
        participant_ids: list[str],
        title: str | None,
        retention_days: int,
        correlation_id: str,
    ) -> Conversation:
        """Crea conversacion en memoria."""
        now = datetime.now(tz=UTC)
        conv = Conversation(
            conversation_id=conversation_id,
            conversation_type=conversation_type,
            created_by=created_by,
            title=title,
            retention_days=retention_days,
            created_at_utc=now,
            updated_at_utc=now,
            participants=[
                Participant(
                    conversation_id=conversation_id,
                    user_id=uid,
                    participant_role=(
                        ParticipantRole.OWNER if uid == created_by else ParticipantRole.MEMBER
                    ),
                    is_active=True,
                )
                for uid in participant_ids
            ],
        )
        self._conversations[conversation_id] = conv
        return conv

    async def list_user_conversations(
        self, user_id: str, limit: int, offset: int, correlation_id: str
    ) -> list[Conversation]:
        """Lista conversaciones del usuario."""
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

    async def is_user_blocked(
        self, sender_id: str, recipient_id: str, correlation_id: str
    ) -> bool:
        """Comprueba bloqueo mutuo."""
        return (sender_id, recipient_id) in self._blocked or (
            recipient_id,
            sender_id,
        ) in self._blocked


class InMemoryMessageRepo(MessageRepository):
    """Repositorio de mensajes en memoria con idempotencia."""

    def __init__(self) -> None:
        """Inicializa almacen en memoria."""
        self.messages: dict[str, ChatMessage] = {}
        self.idempotency: dict[tuple[str, str, str], ChatMessage] = {}

    async def find_by_idempotency_key(
        self,
        conversation_id: str,
        sender_id: str,
        client_message_id: str,
        correlation_id: str,
    ) -> ChatMessage | None:
        """Busca mensaje duplicado."""
        return self.idempotency.get((conversation_id, sender_id, client_message_id))

    async def save_message(
        self, message: ChatMessage, correlation_id: str
    ) -> tuple[ChatMessage, bool]:
        """Guarda mensaje verificando idempotencia."""
        key = (message.conversation_id, message.sender_id, message.client_message_id)
        if key in self.idempotency:
            return self.idempotency[key], True
        self.messages[message.message_id] = message
        self.idempotency[key] = message
        return message, False

    async def get_message(self, message_id: str, correlation_id: str) -> ChatMessage | None:
        """Recupera mensaje por ID."""
        return self.messages.get(message_id)

    async def update_delivery_status(
        self,
        message_id: str,
        recipient_user_id: str,
        status: DeliveryReceiptStatus,
        correlation_id: str,
    ) -> MessageDeliveryReceipt:
        """Devuelve recibo actualizado."""
        now = datetime.now(tz=UTC)
        return MessageDeliveryReceipt(
            message_id=message_id,
            recipient_user_id=recipient_user_id,
            status=status,
            delivered_at_utc=now,
            read_at_utc=now if status == DeliveryReceiptStatus.READ else None,
            updated_at_utc=now,
        )


class StubEncryptionClient:
    """Stub de ENCRYPTION_SERVICE_P1 para pruebas unitarias."""

    def __init__(self) -> None:
        """Inicializa contador de llamadas."""
        self.calls = 0

    async def encrypt_message_payload(
        self,
        plaintext: str,
        conversation_id: str,
        sender_id: str,
        correlation_id: str,
    ) -> EncryptedMessageBlob:
        """Simula cifrado AES-256-GCM con AAD canonico."""
        self.calls += 1
        aad = build_message_aad(conversation_id, sender_id, "v1")
        return EncryptedMessageBlob(
            encrypted_payload=f"enc::{aad}::{len(plaintext)}",
            encryption_key_version="v1",
        )


class StubAuditClient:
    """Stub de AUDIT_SERVICE_P1 para pruebas unitarias."""

    def __init__(self) -> None:
        """Inicializa lista de eventos registrados."""
        self.events: list[dict[str, object]] = []

    async def record_event(self, **kwargs: object) -> None:
        """Registra evento en memoria."""
        self.events.append(kwargs)


async def test_send_message_idempotency_and_aad(test_settings) -> None:
    """Verifica cifrado unico e idempotencia al reenviar mismo client_message_id."""
    now = datetime.now(tz=UTC)
    conv = Conversation(
        conversation_id="conv-1",
        conversation_type=ConversationType.DIRECT,
        created_by="user-a",
        title=None,
        retention_days=365,
        created_at_utc=now,
        updated_at_utc=now,
        participants=[
            Participant("conv-1", "user-a", ParticipantRole.OWNER, True),
            Participant("conv-1", "user-b", ParticipantRole.MEMBER, True),
        ],
    )
    conv_repo = InMemoryConversationRepo({"conv-1": conv}, set())
    msg_repo = InMemoryMessageRepo()
    enc_client = StubEncryptionClient()
    audit_client = StubAuditClient()
    ws_mgr = WebSocketConnectionManager(max_connections_per_user=2)

    service = MessageApplicationService(
        conversation_repo=conv_repo,
        message_repo=msg_repo,
        encryption_client=enc_client,  # type: ignore[arg-type]
        audit_client=audit_client,  # type: ignore[arg-type]
        ws_manager=ws_mgr,
        settings=test_settings,
    )

    cmd = SendMessageCommand(
        sender_id="user-a",
        conversation_id="conv-1",
        client_message_id="client-msg-001",
        plaintext_content="Hola mundo seguro",
        created_at=now,
        correlation_id="corr-1",
        source_ip="127.0.0.1",
    )
    first_msg, first_dup = await service.send_message(cmd)
    second_msg, second_dup = await service.send_message(cmd)

    assert first_dup is False
    assert second_dup is True
    assert first_msg.message_id == second_msg.message_id
    assert first_msg.status == MessageStatus.SENT
    assert enc_client.calls == 1
    assert len(audit_client.events) == 1


async def test_send_message_rejects_blocked_and_non_participant(test_settings) -> None:
    """Verifica rechazo por usuario bloqueado y acceso prohibido anti-IDOR."""
    now = datetime.now(tz=UTC)
    conv = Conversation(
        conversation_id="conv-2",
        conversation_type=ConversationType.DIRECT,
        created_by="user-a",
        title=None,
        retention_days=365,
        created_at_utc=now,
        updated_at_utc=now,
        participants=[
            Participant("conv-2", "user-a", ParticipantRole.OWNER, True),
            Participant("conv-2", "user-b", ParticipantRole.MEMBER, True),
        ],
    )
    conv_repo = InMemoryConversationRepo({"conv-2": conv}, {("user-b", "user-a")})
    service = MessageApplicationService(
        conversation_repo=conv_repo,
        message_repo=InMemoryMessageRepo(),
        encryption_client=StubEncryptionClient(),  # type: ignore[arg-type]
        audit_client=StubAuditClient(),  # type: ignore[arg-type]
        ws_manager=WebSocketConnectionManager(max_connections_per_user=2),
        settings=test_settings,
    )

    with pytest.raises(UserBlockedError):
        await service.send_message(
            SendMessageCommand(
                sender_id="user-a",
                conversation_id="conv-2",
                client_message_id="cmsg-1",
                plaintext_content="Mensaje bloqueado",
                created_at=now,
                correlation_id="corr-2",
                source_ip="127.0.0.1",
            )
        )

    with pytest.raises(ForbiddenConversationAccessError):
        await service.send_message(
            SendMessageCommand(
                sender_id="user-intruder",
                conversation_id="conv-2",
                client_message_id="cmsg-2",
                plaintext_content="Intento IDOR",
                created_at=now,
                correlation_id="corr-3",
                source_ip="127.0.0.1",
            )
        )


def test_message_size_limit_and_log_masking() -> None:
    """Valida limite MAX_MESSAGE_SIZE_BYTES y enmascaramiento de secretos en logs."""
    with pytest.raises(MessageSizeExceededError):
        validate_and_sanitize_message_text("A" * 300, max_bytes=256)

    masked = mask_sensitive_value(
        "details",
        {
            "plaintext": "secreto-usuario",
            "encrypted_payload": "cipher-data",
            "authorization": "Bearer abc.def.ghi",
            "conversation_id": "conv-1",
        },
    )
    assert masked["plaintext"] == "[REDACTED]"
    assert masked["encrypted_payload"] == "[REDACTED]"
    assert masked["authorization"] == "[REDACTED]"
    assert masked["conversation_id"] == "conv-1"


async def test_circuit_breaker_opens_after_failures() -> None:
    """Verifica transicion CLOSED -> OPEN tras superar el umbral de fallos."""
    cb = AsyncCircuitBreaker(
        service_name="ENCRYPTION_SERVICE_P1",
        failure_threshold=2,
        recovery_seconds=30.0,
        half_open_max_calls=1,
    )
    await cb.before_call()
    await cb.record_failure()
    assert cb.state == CircuitState.CLOSED
    await cb.before_call()
    await cb.record_failure()
    assert cb.state == CircuitState.OPEN
    with pytest.raises(UpstreamServiceUnavailableError):
        await cb.before_call()
