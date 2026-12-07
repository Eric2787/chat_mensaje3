"""Servicio de aplicacion para consulta segura, retencion y descifrado de historial."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.application.queries import (
    GetConversationDetailQuery,
    GetConversationMessagesQuery,
    ListUserConversationsQuery,
)
from app.domain.entities import (
    Conversation,
    DecryptedHistoryMessage,
    EncryptedHistoryMessage,
)
from app.domain.exceptions import (
    ForbiddenConversationAccessError,
    ResourceNotFoundError,
    ValidationDomainError,
)
from app.domain.repositories import HistoryRepository
from app.domain.value_objects import CursorPosition
from app.infrastructure.clients.audit_client import AuditServiceClient
from app.infrastructure.clients.encryption_client import EncryptionServiceClient
from app.infrastructure.logging.logger import log_structured_event
from app.security.sanitizer import validate_identifier
from app.utils.cursor import CursorCodec
from app.utils.metrics import (
    HISTORY_ACCESS_DENIED_TOTAL,
    HISTORY_MESSAGES_DECRYPTED_TOTAL,
    HISTORY_QUERIES_TOTAL,
)
from app.utils.time_utils import format_utc_iso, utc_now
from settings import Settings


@dataclass(frozen=True, slots=True)
class MessagesPageResult:
    """Resultado paginado de mensajes descifrados junto con metadatos de cursor y retencion."""

    conversation_id: str
    messages: list[DecryptedHistoryMessage]
    next_cursor: str | None
    has_more: bool
    retention_cutoff_utc: datetime


class HistoryApplicationService:
    """Orquesta anti-IDOR, politica de retencion, paginacion por cursor, descifrado y auditoria."""

    def __init__(
        self,
        history_repo: HistoryRepository,
        encryption_client: EncryptionServiceClient,
        audit_client: AuditServiceClient,
        cursor_codec: CursorCodec,
        settings: Settings,
    ) -> None:
        """Inicializa dependencias del servicio de historial."""
        self._history_repo = history_repo
        self._encryption_client = encryption_client
        self._audit_client = audit_client
        self._cursor_codec = cursor_codec
        self._default_retention_days = settings.default_retention_days
        self._max_page_limit = settings.max_page_limit

    async def list_conversations(
        self, query: ListUserConversationsQuery
    ) -> list[Conversation]:
        """Lista conversaciones autorizadas del usuario y audita la consulta."""
        user_id = validate_identifier(query.user_id, "user_id")
        conversations = await self._history_repo.list_user_conversations(
            user_id=user_id,
            limit=query.limit,
            offset=query.offset,
            correlation_id=query.correlation_id,
        )
        await self._audit_client.record_event(
            actor_id=user_id,
            actor_type="USER",
            action="HISTORY_CONVERSATIONS_LIST",
            resource_type="CHAT_CONVERSATION",
            resource_id="list",
            source_ip=query.source_ip,
            result="SUCCESS",
            correlation_id=query.correlation_id,
            metadata={"returned_count": len(conversations)},
        )
        HISTORY_QUERIES_TOTAL.labels(endpoint="list_conversations", result="success").inc()
        return conversations

    async def get_conversation_detail(
        self, query: GetConversationDetailQuery
    ) -> Conversation:
        """Recupera detalles de conversacion aplicando control estricto anti-IDOR."""
        conversation_id = validate_identifier(query.conversation_id, "conversation_id")
        user_id = validate_identifier(query.user_id, "user_id")

        conversation = await self._load_authorized_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
            correlation_id=query.correlation_id,
            source_ip=query.source_ip,
            endpoint="get_conversation",
        )

        await self._audit_client.record_event(
            actor_id=user_id,
            actor_type="USER",
            action="HISTORY_CONVERSATION_VIEW",
            resource_type="CHAT_CONVERSATION",
            resource_id=conversation_id,
            source_ip=query.source_ip,
            result="SUCCESS",
            correlation_id=query.correlation_id,
            metadata={"conversation_type": conversation.conversation_type.value},
        )
        HISTORY_QUERIES_TOTAL.labels(endpoint="get_conversation", result="success").inc()
        return conversation

    async def get_conversation_messages(
        self, query: GetConversationMessagesQuery
    ) -> MessagesPageResult:
        """Consulta historial paginado por cursor, filtra por retencion y descifra."""
        conversation_id = validate_identifier(query.conversation_id, "conversation_id")
        user_id = validate_identifier(query.user_id, "user_id")

        if query.limit < 1 or query.limit > self._max_page_limit:
            raise ValidationDomainError(
                message=f"El parametro limit debe estar entre 1 y {self._max_page_limit}.",
                code="INVALID_PAGE_LIMIT",
                status_code=422,
            )

        from_utc = self._normalize_utc(query.from_utc)
        to_utc = self._normalize_utc(query.to_utc)
        if from_utc is not None and to_utc is not None and from_utc > to_utc:
            raise ValidationDomainError(
                message="El parametro from_utc no puede ser posterior a to_utc.",
                code="INVALID_TIME_RANGE",
                status_code=400,
            )

        decoded_cursor: CursorPosition | None = None
        if query.cursor is not None and query.cursor.strip():
            decoded_cursor = self._cursor_codec.decode(query.cursor.strip())

        conversation = await self._load_authorized_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
            correlation_id=query.correlation_id,
            source_ip=query.source_ip,
            endpoint="get_messages",
        )

        effective_retention_days = min(
            conversation.retention_days, self._default_retention_days
        )
        retention_cutoff = utc_now() - timedelta(days=effective_retention_days)

        if to_utc is not None and to_utc < retention_cutoff:
            await self._audit_client.record_event(
                actor_id=user_id,
                actor_type="USER",
                action="HISTORY_MESSAGES_READ",
                resource_type="CHAT_CONVERSATION",
                resource_id=conversation_id,
                source_ip=query.source_ip,
                result="SUCCESS",
                correlation_id=query.correlation_id,
                metadata={
                    "returned_count": 0,
                    "retention_filtered": True,
                    "retention_days": effective_retention_days,
                },
            )
            HISTORY_QUERIES_TOTAL.labels(endpoint="get_messages", result="success").inc()
            return MessagesPageResult(
                conversation_id=conversation_id,
                messages=[],
                next_cursor=None,
                has_more=False,
                retention_cutoff_utc=retention_cutoff,
            )

        effective_from_utc = (
            max(from_utc, retention_cutoff) if from_utc is not None else retention_cutoff
        )

        # Solicitamos limit + 1 para determinar has_more con precision sin consulta extra.
        raw_messages = await self._history_repo.query_conversation_messages(
            conversation_id=conversation_id,
            from_utc=effective_from_utc,
            to_utc=to_utc,
            cursor=decoded_cursor,
            limit=query.limit + 1,
            correlation_id=query.correlation_id,
        )

        # Defensa en profundidad: filtra cualquier mensaje expirado fuera de la ventana de retencion.
        retained_messages = [
            msg for msg in raw_messages if msg.created_at >= retention_cutoff
        ]
        has_more = len(retained_messages) > query.limit
        page_encrypted = retained_messages[: query.limit]

        decrypted_messages = await self._decrypt_page(
            encrypted_messages=page_encrypted,
            correlation_id=query.correlation_id,
        )

        next_cursor: str | None = None
        if has_more and page_encrypted:
            last_msg = page_encrypted[-1]
            next_cursor = self._cursor_codec.encode(
                CursorPosition(
                    created_at=last_msg.created_at,
                    message_id=last_msg.message_id,
                )
            )

        await self._audit_client.record_event(
            actor_id=user_id,
            actor_type="USER",
            action="HISTORY_MESSAGES_READ",
            resource_type="CHAT_CONVERSATION",
            resource_id=conversation_id,
            source_ip=query.source_ip,
            result="SUCCESS",
            correlation_id=query.correlation_id,
            metadata={
                "returned_count": len(decrypted_messages),
                "has_more": has_more,
                "retention_days": effective_retention_days,
                "retention_cutoff_utc": format_utc_iso(retention_cutoff),
            },
        )
        HISTORY_MESSAGES_DECRYPTED_TOTAL.inc(len(decrypted_messages))
        HISTORY_QUERIES_TOTAL.labels(endpoint="get_messages", result="success").inc()
        log_structured_event(
            level=logging.INFO,
            event_name="history_messages_read",
            result="SUCCESS",
            actor_id=user_id,
            correlation_id=query.correlation_id,
            source_ip=query.source_ip,
            details={
                "conversation_id": conversation_id,
                "returned_count": len(decrypted_messages),
                "has_more": has_more,
            },
        )
        return MessagesPageResult(
            conversation_id=conversation_id,
            messages=decrypted_messages,
            next_cursor=next_cursor,
            has_more=has_more,
            retention_cutoff_utc=retention_cutoff,
        )

    async def _load_authorized_conversation(
        self,
        *,
        conversation_id: str,
        user_id: str,
        correlation_id: str,
        source_ip: str,
        endpoint: str,
    ) -> Conversation:
        """Verifica existencia de conversacion y pertenencia activa del usuario (anti-IDOR)."""
        conversation = await self._history_repo.get_conversation(
            conversation_id=conversation_id,
            correlation_id=correlation_id,
        )
        if conversation is None:
            HISTORY_QUERIES_TOTAL.labels(endpoint=endpoint, result="not_found").inc()
            raise ResourceNotFoundError(
                message="La conversacion solicitada no existe.",
                code="CONVERSATION_NOT_FOUND",
            )

        is_active_participant = any(
            p.user_id == user_id and p.is_active for p in conversation.participants
        )
        if not is_active_participant:
            HISTORY_ACCESS_DENIED_TOTAL.inc()
            HISTORY_QUERIES_TOTAL.labels(endpoint=endpoint, result="denied").inc()
            await self._audit_client.record_event(
                actor_id=user_id,
                actor_type="USER",
                action="HISTORY_ACCESS_DENIED",
                resource_type="CHAT_CONVERSATION",
                resource_id=conversation_id,
                source_ip=source_ip,
                result="DENIED",
                correlation_id=correlation_id,
                metadata={"reason": "FORBIDDEN_CONVERSATION_ACCESS"},
            )
            raise ForbiddenConversationAccessError()

        return conversation

    async def _decrypt_page(
        self,
        *,
        encrypted_messages: list[EncryptedHistoryMessage],
        correlation_id: str,
    ) -> list[DecryptedHistoryMessage]:
        """Descifra de forma concurrente y acotada los mensajes autorizados."""
        if not encrypted_messages:
            return []

        semaphore = asyncio.Semaphore(10)

        async def decrypt_single(item: EncryptedHistoryMessage) -> DecryptedHistoryMessage:
            """Descifra un unico mensaje validando su AAD canonico."""
            async with semaphore:
                plaintext = await self._encryption_client.decrypt_message_payload(
                    encrypted_payload=item.encrypted_payload,
                    encryption_key_version=item.encryption_key_version,
                    conversation_id=item.conversation_id,
                    sender_id=item.sender_id,
                    correlation_id=correlation_id,
                )
            return DecryptedHistoryMessage(
                message_id=item.message_id,
                client_message_id=item.client_message_id,
                conversation_id=item.conversation_id,
                sender_id=item.sender_id,
                content=plaintext,
                encryption_key_version=item.encryption_key_version,
                created_at=item.created_at,
                server_received_at=item.server_received_at,
                status=item.status,
                correlation_id=item.correlation_id,
            )

        return list(await asyncio.gather(*(decrypt_single(m) for m in encrypted_messages)))

    @staticmethod
    def _normalize_utc(value: datetime | None) -> datetime | None:
        """Asegura zona horaria UTC para comparaciones temporales."""
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
