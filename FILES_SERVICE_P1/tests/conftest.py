"""Configuracion y dobles en memoria para pruebas de FILES_SERVICE_P1."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import SecretStr

from app.api.dependencies import ServiceContainer
from app.domain.entities import (
    ChatFile,
    Conversation,
    ConversationParticipant,
    WrappedDekEnvelope,
)
from app.domain.exceptions import ConflictError, FileIntegrityError, ResourceNotFoundError
from app.domain.repositories import (
    AuditGateway,
    ConversationAccessRepository,
    FileMetadataRepository,
    KeyWrappingGateway,
)
from app.domain.value_objects import ConversationType, FileStatus
from app.infrastructure.storage.local_encrypted_storage import LocalEncryptedBlobStorage
from settings import Settings


def _b64url(data: bytes) -> str:
    """Codifica bytes en Base64URL sin padding."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def make_test_hs256_jwt(
    user_id: str,
    secret: str,
    *,
    roles: list[str] | None = None,
    issuer: str = "AUTHENTICATION_SERVICE_P1",
    audience: str = "chat_distribuido_p1",
    expired: bool = False,
) -> str:
    """Genera un JWT HS256 firmado para escenarios de prueba."""
    now = datetime.now(tz=UTC)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(minutes=30)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "iss": issuer,
        "aud": audience,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "roles": roles or ["USER"],
        "permissions": ["chat:send", "chat:read_history"],
        "jti": f"jti-{user_id}",
        "token_type": "access",
    }
    header_b64 = _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url(sig)}"


def generate_test_rsa_pair() -> tuple[rsa.RSAPrivateKey, str]:
    """Genera un par RSA efimero en memoria para pruebas RS256."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return private_key, public_pem


def make_test_rs256_jwt(
    user_id: str,
    private_key: rsa.RSAPrivateKey,
    *,
    role: str = "USER",
    issuer: str = "AUTHENTICATION_SERVICE_P1",
    audience: str = "chat_distribuido_p1",
    exp_offset: int = 300,
) -> str:
    """Firma un JWT RS256 efimero para pruebas."""
    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "role": role,
        "iss": issuer,
        "aud": audience,
        "iat": now,
        "exp": now + exp_offset,
        "jti": str(uuid.uuid4()),
        "token_type": "access",
    }
    header_b64 = _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{header_b64}.{payload_b64}.{_b64url(sig)}"


@dataclass
class FakeConversationRepo(ConversationAccessRepository):
    """Doble en memoria para conversaciones y bloqueos."""

    conversations: dict[str, Conversation] = field(default_factory=dict)
    blocked_pairs: set[tuple[str, str]] = field(default_factory=set)

    async def get_conversation(
        self, conversation_id: str, correlation_id: str
    ) -> Conversation | None:
        """Retorna conversacion registrada o None."""
        _ = correlation_id
        return self.conversations.get(conversation_id)

    async def is_user_blocked(
        self, sender_id: str, recipient_id: str, correlation_id: str
    ) -> bool:
        """Verifica bloqueo en cualquier direccion."""
        _ = correlation_id
        return (sender_id, recipient_id) in self.blocked_pairs or (
            recipient_id,
            sender_id,
        ) in self.blocked_pairs


@dataclass
class FakeFileRepo(FileMetadataRepository):
    """Doble en memoria para metadatos de archivos con idempotencia."""

    files: dict[str, ChatFile] = field(default_factory=dict)
    idempotency: dict[tuple[str, str, str], str] = field(default_factory=dict)
    fail_on_save: bool = False

    async def find_by_idempotency_key(
        self,
        *,
        conversation_id: str,
        sender_id: str,
        client_file_id: str,
        correlation_id: str,
    ) -> ChatFile | None:
        """Busca archivo por clave de idempotencia."""
        _ = correlation_id
        fid = self.idempotency.get((conversation_id, sender_id, client_file_id))
        return self.files.get(fid) if fid else None

    async def save_file(
        self, *, file_record: ChatFile, correlation_id: str
    ) -> tuple[ChatFile, bool]:
        """Guarda archivo o retorna replay si ya existe la clave logica."""
        _ = correlation_id
        if self.fail_on_save:
            raise ConflictError("Fallo simulado de base de datos.", code="DB_SAVE_FAILED")
        key = (
            file_record.conversation_id,
            file_record.sender_id,
            file_record.client_file_id,
        )
        existing_id = self.idempotency.get(key)
        if existing_id is not None:
            return self.files[existing_id], True
        self.files[file_record.file_id] = file_record
        self.idempotency[key] = file_record.file_id
        return file_record, False

    async def get_file(self, *, file_id: str, correlation_id: str) -> ChatFile | None:
        """Retorna archivo activo o None."""
        _ = correlation_id
        record = self.files.get(file_id)
        if record is None or record.is_deleted:
            return None
        return record

    async def list_conversation_files(
        self,
        *,
        conversation_id: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[ChatFile]:
        """Lista archivos activos de la conversacion."""
        _ = correlation_id
        items = [
            f
            for f in self.files.values()
            if f.conversation_id == conversation_id and not f.is_deleted
        ]
        items.sort(key=lambda item: item.created_at_utc, reverse=True)
        return items[offset : offset + limit]

    async def soft_delete_file(self, *, file_id: str, correlation_id: str) -> ChatFile:
        """Marca archivo como eliminado logicamente."""
        _ = correlation_id
        existing = self.files.get(file_id)
        if existing is None or existing.is_deleted:
            raise ResourceNotFoundError("Archivo no encontrado.", code="FILE_NOT_FOUND")
        deleted = ChatFile(
            file_id=existing.file_id,
            client_file_id=existing.client_file_id,
            conversation_id=existing.conversation_id,
            sender_id=existing.sender_id,
            message_id=existing.message_id,
            original_filename=existing.original_filename,
            content_type=existing.content_type,
            size_bytes=existing.size_bytes,
            encrypted_size_bytes=existing.encrypted_size_bytes,
            sha256_plaintext=existing.sha256_plaintext,
            storage_key=existing.storage_key,
            wrapped_dek_ciphertext=existing.wrapped_dek_ciphertext,
            wrapped_dek_nonce=existing.wrapped_dek_nonce,
            file_nonce=existing.file_nonce,
            encryption_key_version=existing.encryption_key_version,
            status=FileStatus.DELETED,
            is_deleted=True,
            correlation_id=existing.correlation_id,
            created_at_utc=existing.created_at_utc,
            deleted_at_utc=datetime.now(UTC),
        )
        self.files[file_id] = deleted
        return deleted


class FakeKeyWrappingGateway(KeyWrappingGateway):
    """Doble en memoria de ENCRYPTION_SERVICE_P1 usando AES-256-GCM real."""

    def __init__(self, key_version: str = "v1") -> None:
        """Inicializa KEK efimera en memoria."""
        self._kek = os.urandom(32)
        self._key_version = key_version

    @staticmethod
    def _build_aad(
        *,
        file_id: str,
        conversation_id: str,
        sender_id: str,
        sha256_plaintext: str,
        key_version: str,
    ) -> bytes:
        return (
            f"conversation_id={conversation_id}|sender_id={sender_id}|"
            f"file_id={file_id}|sha256={sha256_plaintext}|"
            f"key_version={key_version}|purpose=file_key"
        ).encode("utf-8")

    async def wrap_dek(
        self,
        *,
        dek_b64: str,
        file_id: str,
        conversation_id: str,
        sender_id: str,
        sha256_plaintext: str,
        correlation_id: str,
    ) -> WrappedDekEnvelope:
        """Envuelve DEK con AES-256-GCM."""
        _ = correlation_id
        nonce = os.urandom(12)
        aad = self._build_aad(
            file_id=file_id,
            conversation_id=conversation_id,
            sender_id=sender_id,
            sha256_plaintext=sha256_plaintext,
            key_version=self._key_version,
        )
        ct = AESGCM(self._kek).encrypt(nonce, dek_b64.encode("utf-8"), aad)
        return WrappedDekEnvelope(
            ciphertext_b64=base64.b64encode(ct).decode("ascii"),
            nonce_b64=base64.b64encode(nonce).decode("ascii"),
            encryption_key_version=self._key_version,
        )

    async def unwrap_dek(
        self,
        *,
        wrapped_dek_ciphertext: str,
        wrapped_dek_nonce: str,
        encryption_key_version: str,
        file_id: str,
        conversation_id: str,
        sender_id: str,
        sha256_plaintext: str,
        correlation_id: str,
    ) -> str:
        """Desenvuelve DEK validando AAD del archivo."""
        _ = correlation_id
        aad = self._build_aad(
            file_id=file_id,
            conversation_id=conversation_id,
            sender_id=sender_id,
            sha256_plaintext=sha256_plaintext,
            key_version=encryption_key_version,
        )
        try:
            pt = AESGCM(self._kek).decrypt(
                base64.b64decode(wrapped_dek_nonce),
                base64.b64decode(wrapped_dek_ciphertext),
                aad,
            )
            return pt.decode("utf-8")
        except Exception as exc:
            raise FileIntegrityError("Fallo al desenvolver DEK del archivo.") from exc


@dataclass
class FakeAuditGateway(AuditGateway):
    """Registra eventos de auditoria en memoria para aserciones en pruebas."""

    events: list[dict[str, Any]] = field(default_factory=list)

    async def record_event(
        self,
        *,
        actor_id: str,
        actor_type: str,
        action: str,
        resource_type: str,
        resource_id: str,
        source_ip: str,
        result: str,
        correlation_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Almacena evento en memoria."""
        self.events.append(
            {
                "actor_id": actor_id,
                "actor_type": actor_type,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "source_ip": source_ip,
                "result": result,
                "correlation_id": correlation_id,
                "metadata": metadata or {},
            }
        )


def build_test_settings(tmp_path: Path, jwt_secret: str) -> Settings:
    """Construye Settings aislados para pruebas."""
    return Settings(
        service_name="FILES_SERVICE_P1",
        service_version="1.0.0",
        environment="test",
        host="127.0.0.1",
        port=8008,
        log_dir=tmp_path / "logs",
        files_storage_dir=tmp_path / "storage",
        max_file_size_bytes=1024 * 64,
        cors_allowed_origins=["https://localhost:8443"],
        jwt_algorithm="HS256",
        jwt_issuer="AUTHENTICATION_SERVICE_P1",
        jwt_audience="chat_distribuido_p1",
        jwt_secret_key=SecretStr(jwt_secret),
        service_auth_token=SecretStr("pytest-internal-service-token-value-32"),
        database_service_url="https://localhost:8007",
        encryption_service_url="https://localhost:8006",
        audit_service_url="https://localhost:8005",
        tls_enabled=False,
    )


def build_test_container(
    tmp_path: Path,
    jwt_secret: str,
) -> tuple[ServiceContainer, FakeConversationRepo, FakeFileRepo, FakeAuditGateway]:
    """Construye contenedor completo con almacenamiento real en tmp_path y dobles en memoria."""
    settings = build_test_settings(tmp_path, jwt_secret)
    conv_repo = FakeConversationRepo(
        conversations={
            "conv-1": Conversation(
                conversation_id="conv-1",
                conversation_type=ConversationType.DIRECT,
                participants=[
                    ConversationParticipant(user_id="user-alice", role="OWNER", is_active=True),
                    ConversationParticipant(user_id="user-bob", role="MEMBER", is_active=True),
                ],
            )
        }
    )
    file_repo = FakeFileRepo()
    blob_storage = LocalEncryptedBlobStorage(settings.files_storage_dir)
    key_gateway = FakeKeyWrappingGateway()
    audit_gateway = FakeAuditGateway()
    container = ServiceContainer.build_custom(
        settings=settings,
        conversation_repo=conv_repo,
        file_repo=file_repo,
        blob_storage=blob_storage,
        key_gateway=key_gateway,
        audit_gateway=audit_gateway,
    )
    return container, conv_repo, file_repo, audit_gateway


@pytest.fixture
def test_jwt_secret() -> str:
    """Devuelve secreto efimero exclusivo para pruebas."""
    return "pytest-hs256-signing-secret-minimum-32-chars"


@pytest.fixture
def test_settings(tmp_path: Path, test_jwt_secret: str) -> Settings:
    """Fixture Settings de prueba."""
    return build_test_settings(tmp_path, test_jwt_secret)
