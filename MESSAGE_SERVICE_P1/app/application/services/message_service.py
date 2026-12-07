"""Servicio de aplicacion para envio idempotente, cifrado, entrega y lectura de mensajes."""

from __future__ import annotations

import logging
import uuid

from app.application.commands import SendMessageCommand, UpdateDeliveryStatusCommand
from app.application.services.websocket_manager import WebSocketConnectionManager
from app.domain.entities import ChatMessage, Conversation, MessageDeliveryReceipt
from app.domain.exceptions import (
    ForbiddenConversationAccessError,
    ResourceNotFoundError,
    ServiceBaseError,
    UserBlockedError,
    ValidationDomainError,
)
from app.domain.repositories import ConversationRepository, MessageRepository
from app.domain.value_objects import ConversationType, DeliveryReceiptStatus, MessageStatus
from app.infrastructure.clients.audit_client import AuditServiceClient
from app.infrastructure.clients.encryption_client import EncryptionServiceClient
from app.infrastructure.logging.logger import log_structured_event
from app.security.sanitizer import validate_and_sanitize_message_text, validate_identifier
from app.utils.metrics import MESSAGES_PROCESSED_TOTAL, MESSAGES_REJECTED_TOTAL
from app.utils.time_utils import format_utc_iso, utc_now
from settings import Settings


class MessageApplicationService:
    """Orquesta validacion, idempotencia, cifrado, persistencia, auditoria y WS."""

    def __init__(
        self,
        conversation_repo: ConversationRepository,
        message_repo: MessageRepository,
        encryption_client: EncryptionServiceClient,
        audit_client: AuditServiceClient,
        ws_manager: WebSocketConnectionManager,
        settings: Settings,
    ) -> None:
        """Inicializa repositorios y clientes requeridos por el flujo de mensajeria."""
        self._conversation_repo = conversation_repo
        self._message_repo = message_repo
        self._encryption_client = encryption_client
        self._audit_client = audit_client
        self._ws_manager = ws_manager
        self._max_message_size_bytes = settings.max_message_size_bytes

    async def send_message(self, command: SendMessageCommand) -> tuple[ChatMessage, bool]:
        """Procesa un mensaje nuevo o replay idempotente garantizando seguridad y auditoria."""
        try:
            sender_id = validate_identifier(command.sender_id, "sender_id")
            conversation_id = validate_identifier(command.conversation_id, "conversation_id")
            client_message_id = validate_identifier(
                command.client_message_id, "client_message_id", max_length=64
            )
            cleaned_text, payload_size_bytes = validate_and_sanitize_message_text(
                command.plaintext_content, self._max_message_size_bytes
            )
        except ServiceBaseError as exc:
            MESSAGES_REJECTED_TOTAL.labels(reason=exc.code, transport=command.transport).inc()
            raise

        # 1. Verificacion previa de idempotencia (evita doble cifrado y duplicados)
        existing = await self._message_repo.find_by_idempotency_key(
            conversation_id=conversation_id,
            sender_id=sender_id,
            client_message_id=client_message_id,
            correlation_id=command.correlation_id,
        )
        if existing is not None:
            MESSAGES_PROCESSED_TOTAL.labels(
                status="idempotent_replay", transport=command.transport
            ).inc()
            return existing, True

        # 2. Verificacion de existencia de conversacion y membresia activa (anti-IDOR)
        conversation = await self._load_authorized_conversation(
            conversation_id=conversation_id,
            user_id=sender_id,
            correlation_id=command.correlation_id,
            source_ip=command.source_ip,
            transport=command.transport,
        )

        active_participants = [p.user_id for p in conversation.participants if p.is_active]

        # 3. Validacion de bloqueos entre remitente y destinatarios
        await self._enforce_no_blocks(
            conversation=conversation,
            sender_id=sender_id,
            active_participants=active_participants,
            correlation_id=command.correlation_id,
            source_ip=command.source_ip,
            transport=command.transport,
        )

        # 4. Delegacion de cifrado AES-256-GCM en ENCRYPTION_SERVICE_P1
        encrypted_blob = await self._encryption_client.encrypt_message_payload(
            plaintext=cleaned_text,
            conversation_id=conversation_id,
            sender_id=sender_id,
            correlation_id=command.correlation_id,
        )

        now_utc = utc_now()
        created_at = command.created_at or now_utc
        candidate_message = ChatMessage(
            message_id=str(uuid.uuid4()),
            client_message_id=client_message_id,
            conversation_id=conversation_id,
            sender_id=sender_id,
            encrypted_payload=encrypted_blob.encrypted_payload,
            encryption_key_version=encrypted_blob.encryption_key_version,
            created_at=created_at,
            server_received_at=now_utc,
            status=MessageStatus.SENT,
            correlation_id=command.correlation_id,
            payload_size_bytes=payload_size_bytes,
        )

        # 5. Persistencia atomica con proteccion de unicidad idempotente en DATABASE_SERVICE_P1
        persisted, is_duplicate = await self._message_repo.save_message(
            message=candidate_message,
            correlation_id=command.correlation_id,
        )
        if is_duplicate:
            MESSAGES_PROCESSED_TOTAL.labels(
                status="idempotent_replay", transport=command.transport
            ).inc()
            return persisted, True

        # 6. Registro de auditoria sin texto plano ni carga cifrada
        await self._audit_client.record_event(
            actor_id=sender_id,
            actor_type="USER",
            action="MESSAGE_SENT",
            resource_type="CHAT_MESSAGE",
            resource_id=persisted.message_id,
            source_ip=command.source_ip,
            result="SUCCESS",
            correlation_id=command.correlation_id,
            metadata={
                "conversation_id": persisted.conversation_id,
                "encryption_key_version": persisted.encryption_key_version,
                "payload_size_bytes": payload_size_bytes,
                "transport": command.transport,
            },
        )

        # 7. Difusion en tiempo real a participantes activos conectados via WebSocket
        await self._ws_manager.broadcast_to_participants(
            participant_user_ids=active_participants,
            conversation_id=conversation_id,
            event_payload={
                "type": "message.created",
                "payload": {
                    "message_id": persisted.message_id,
                    "client_message_id": persisted.client_message_id,
                    "conversation_id": persisted.conversation_id,
                    "sender_id": persisted.sender_id,
                    "encrypted_payload": persisted.encrypted_payload,
                    "encryption_key_version": persisted.encryption_key_version,
                    "created_at": format_utc_iso(persisted.created_at),
                    "server_received_at": format_utc_iso(persisted.server_received_at),
                    "status": persisted.status.value,
                    "correlation_id": persisted.correlation_id,
                },
            },
            correlation_id=command.correlation_id,
        )

        MESSAGES_PROCESSED_TOTAL.labels(status="sent", transport=command.transport).inc()
        log_structured_event(
            level=logging.INFO,
            event_name="message_sent",
            result="SUCCESS",
            actor_id=sender_id,
            correlation_id=command.correlation_id,
            source_ip=command.source_ip,
            details={
                "message_id": persisted.message_id,
                "conversation_id": persisted.conversation_id,
                "transport": command.transport,
            },
        )
        return persisted, False

    async def update_delivery_status(
        self,
        command: UpdateDeliveryStatusCommand,
    ) -> MessageDeliveryReceipt:
        """Registra confirmacion DELIVERED o READ validando pertenencia a la conversacion."""
        message_id = validate_identifier(command.message_id, "message_id")
        recipient_id = validate_identifier(command.recipient_user_id, "recipient_user_id")

        message = await self._message_repo.get_message(
            message_id=message_id,
            correlation_id=command.correlation_id,
        )
        if message is None:
            raise ResourceNotFoundError(
                message="Mensaje no encontrado.",
                code="MESSAGE_NOT_FOUND",
            )

        conversation = await self._load_authorized_conversation(
            conversation_id=message.conversation_id,
            user_id=recipient_id,
            correlation_id=command.correlation_id,
            source_ip=command.source_ip,
            transport=command.transport,
        )

        if recipient_id == message.sender_id:
            raise ValidationDomainError(
                message="El remitente no puede confirmar entrega o lectura de su propio mensaje.",
                code="SELF_RECEIPT_NOT_ALLOWED",
                status_code=400,
            )

        receipt = await self._message_repo.update_delivery_status(
            message_id=message_id,
            recipient_user_id=recipient_id,
            status=command.status,
            correlation_id=command.correlation_id,
        )

        action_name = (
            "MESSAGE_DELIVERED"
            if command.status == DeliveryReceiptStatus.DELIVERED
            else "MESSAGE_READ"
        )
        await self._audit_client.record_event(
            actor_id=recipient_id,
            actor_type="USER",
            action=action_name,
            resource_type="CHAT_MESSAGE",
            resource_id=message_id,
            source_ip=command.source_ip,
            result="SUCCESS",
            correlation_id=command.correlation_id,
            metadata={"conversation_id": message.conversation_id},
        )

        active_participants = [p.user_id for p in conversation.participants if p.is_active]
        await self._ws_manager.broadcast_to_participants(
            participant_user_ids=active_participants,
            conversation_id=message.conversation_id,
            event_payload={
                "type": f"message.{command.status.value.lower()}",
                "payload": {
                    "message_id": receipt.message_id,
                    "conversation_id": message.conversation_id,
                    "recipient_user_id": receipt.recipient_user_id,
                    "status": receipt.status.value,
                    "delivered_at_utc": (
                        format_utc_iso(receipt.delivered_at_utc)
                        if receipt.delivered_at_utc
                        else None
                    ),
                    "read_at_utc": (
                        format_utc_iso(receipt.read_at_utc) if receipt.read_at_utc else None
                    ),
                },
            },
            correlation_id=command.correlation_id,
        )
        return receipt

    async def authorize_conversation_access(
        self,
        conversation_id: str,
        user_id: str,
        correlation_id: str,
        source_ip: str,
    ) -> Conversation:
        """Verifica que el usuario pertenece activamente a la conversacion (uso REST y WS)."""
        return await self._load_authorized_conversation(
            conversation_id=validate_identifier(conversation_id, "conversation_id"),
            user_id=validate_identifier(user_id, "user_id"),
            correlation_id=correlation_id,
            source_ip=source_ip,
            transport="ws",
        )

    async def _load_authorized_conversation(
        self,
        *,
        conversation_id: str,
        user_id: str,
        correlation_id: str,
        source_ip: str,
        transport: str,
    ) -> Conversation:
        """Carga conversacion y valida membresia activa (anti-IDOR)."""
        conversation = await self._conversation_repo.get_conversation(
            conversation_id=conversation_id,
            correlation_id=correlation_id,
        )
        if conversation is None:
            MESSAGES_REJECTED_TOTAL.labels(
                reason="CONVERSATION_NOT_FOUND", transport=transport
            ).inc()
            raise ResourceNotFoundError(
                message="La conversacion solicitada no existe.",
                code="CONVERSATION_NOT_FOUND",
            )

        is_active_member = any(
            p.user_id == user_id and p.is_active for p in conversation.participants
        )
        if not is_active_member:
            MESSAGES_REJECTED_TOTAL.labels(
                reason="FORBIDDEN_CONVERSATION_ACCESS", transport=transport
            ).inc()
            await self._audit_client.record_event(
                actor_id=user_id,
                actor_type="USER",
                action="CONVERSATION_ACCESS_DENIED",
                resource_type="CHAT_CONVERSATION",
                resource_id=conversation_id,
                source_ip=source_ip,
                result="DENIED",
                correlation_id=correlation_id,
                metadata={"reason": "NOT_ACTIVE_PARTICIPANT"},
            )
            raise ForbiddenConversationAccessError()

        return conversation

    async def _enforce_no_blocks(
        self,
        *,
        conversation: Conversation,
        sender_id: str,
        active_participants: list[str],
        correlation_id: str,
        source_ip: str,
        transport: str,
    ) -> None:
        """Verifica bloqueos entre remitente y destinatarios antes de cifrar o guardar."""
        others = [uid for uid in active_participants if uid != sender_id]
        if conversation.conversation_type == ConversationType.DIRECT:
            for recipient_id in others:
                if await self._conversation_repo.is_user_blocked(
                    sender_id=sender_id,
                    recipient_id=recipient_id,
                    correlation_id=correlation_id,
                ):
                    MESSAGES_REJECTED_TOTAL.labels(
                        reason="USER_BLOCKED", transport=transport
                    ).inc()
                    await self._audit_client.record_event(
                        actor_id=sender_id,
                        actor_type="USER",
                        action="MESSAGE_SEND_BLOCKED",
                        resource_type="CHAT_CONVERSATION",
                        resource_id=conversation.conversation_id,
                        source_ip=source_ip,
                        result="DENIED",
                        correlation_id=correlation_id,
                        metadata={"reason": "USER_BLOCKED"},
                    )
                    raise UserBlockedError()
        elif others:
            # En grupos se impide envio si todos los demas destinatarios bloquearon al emisor.
            blocked_flags = [
                await self._conversation_repo.is_user_blocked(
                    sender_id=sender_id,
                    recipient_id=recipient_id,
                    correlation_id=correlation_id,
                )
                for recipient_id in others
            ]
            if all(blocked_flags):
                MESSAGES_REJECTED_TOTAL.labels(
                    reason="USER_BLOCKED", transport=transport
                ).inc()
                raise UserBlockedError()
