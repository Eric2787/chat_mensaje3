"""Fixtures compartidos y dobles en memoria para pruebas de AUTHENTICATION_SERVICE_P1."""

from __future__ import annotations

import os
import secrets
from datetime import datetime
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.domain.entities.auth_entities import (
    AuthSession,
    RefreshTokenRecord,
    UserCredentials,
)
from app.domain.exceptions.auth_exceptions import UserAlreadyExistsError
from app.domain.repositories.auth_repository import AuthRepository
from app.domain.value_objects.role import Role
from app.infrastructure.clients.audit_client import AuditEventPayload, AuditServiceClient


def _bootstrap_test_env(tmp_path: Path) -> tuple[Path, Path, str, str]:
    """Genera llaves RSA y secretos efimeros en tiempo de ejecucion."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    priv_path = tmp_path / "test_jwt_private.pem"
    pub_path = tmp_path / "test_jwt_public.pem"
    priv_path.write_bytes(priv_pem)
    pub_path.write_bytes(pub_pem)

    internal_token = secrets.token_urlsafe(32)
    client_secret = secrets.token_urlsafe(32)

    os.environ["ENVIRONMENT"] = "test"
    os.environ["JWT_PRIVATE_KEY_PATH"] = str(priv_path)
    os.environ["JWT_PUBLIC_KEY_PATH"] = str(pub_path)
    os.environ["DATABASE_SERVICE_URL"] = "https://db.test.local:8004"
    os.environ["AUDIT_SERVICE_URL"] = "https://audit.test.local:8006"
    os.environ["INTERNAL_SERVICE_TOKEN"] = internal_token
    os.environ["SERVICE_CLIENT_SECRET"] = client_secret
    os.environ["LOG_FILE_PATH"] = str(tmp_path / "auth_test.log")
    return priv_path, pub_path, internal_token, client_secret


class InMemoryAuthRepository(AuthRepository):
    """Repositorio en memoria para pruebas aisladas sin ORACLE ni red."""

    def __init__(self) -> None:
        self.credentials_by_id: dict[str, UserCredentials] = {}
        self.id_by_username: dict[str, str] = {}
        self.emails: set[str] = set()
        self.sessions: dict[str, AuthSession] = {}
        self.refresh_tokens_by_hash: dict[str, RefreshTokenRecord] = {}
        self.refresh_tokens_by_id: dict[str, RefreshTokenRecord] = {}
        self.healthy: bool = True

    async def create_user_with_credentials(
        self,
        *,
        user_id: str,
        username: str,
        display_name: str,
        email: str,
        password_hash: str,
        role: Role,
        correlation_id: str,
    ) -> UserCredentials:
        """Almacena usuario y credenciales validando unicidad."""
        if username.lower() in self.id_by_username or email.lower() in self.emails:
            raise UserAlreadyExistsError("Usuario o correo duplicado.")
        creds = UserCredentials(
            user_id=user_id,
            username=username,
            email=email,
            display_name=display_name,
            password_hash=password_hash,
            role=role,
            failed_attempts=0,
            locked_until_utc=None,
            is_enabled=True,
            is_active=True,
        )
        self.credentials_by_id[user_id] = creds
        self.id_by_username[username.lower()] = user_id
        self.emails.add(email.lower())
        return creds

    async def get_credentials_by_username(
        self,
        *,
        username: str,
        correlation_id: str,
    ) -> UserCredentials | None:
        """Busca credenciales por username."""
        uid = self.id_by_username.get(username.lower())
        return self.credentials_by_id.get(uid) if uid else None

    async def get_credentials_by_user_id(
        self,
        *,
        user_id: str,
        correlation_id: str,
    ) -> UserCredentials | None:
        """Busca credenciales por user_id."""
        return self.credentials_by_id.get(user_id)

    async def update_login_state(
        self,
        *,
        user_id: str,
        failed_attempts: int,
        locked_until_utc: datetime | None,
        correlation_id: str,
    ) -> None:
        """Actualiza intentos fallidos y bloqueo temporal."""
        creds = self.credentials_by_id[user_id]
        creds.failed_attempts = failed_attempts
        creds.locked_until_utc = locked_until_utc

    async def update_password_hash(
        self,
        *,
        user_id: str,
        password_hash: str,
        changed_at_utc: datetime,
        correlation_id: str,
    ) -> None:
        """Actualiza hash Argon2id."""
        creds = self.credentials_by_id[user_id]
        creds.password_hash = password_hash
        creds.password_changed_utc = changed_at_utc

    async def create_session(
        self,
        *,
        session: AuthSession,
        correlation_id: str,
    ) -> AuthSession:
        """Registra nueva sesion."""
        self.sessions[session.session_id] = session
        return session

    async def get_session(
        self,
        *,
        session_id: str,
        correlation_id: str,
    ) -> AuthSession | None:
        """Obtiene sesion por ID."""
        return self.sessions.get(session_id)

    async def revoke_session(
        self,
        *,
        session_id: str,
        reason: str,
        correlation_id: str,
    ) -> None:
        """Revoca una sesion."""
        session = self.sessions.get(session_id)
        if session:
            session.revoked = True
            session.revoked_reason = reason

    async def revoke_all_user_sessions(
        self,
        *,
        user_id: str,
        reason: str,
        correlation_id: str,
    ) -> int:
        """Revoca todas las sesiones y refresh tokens de un usuario."""
        count = 0
        for session in self.sessions.values():
            if session.user_id == user_id and not session.revoked:
                session.revoked = True
                session.revoked_reason = reason
                count += 1
        for token in self.refresh_tokens_by_id.values():
            if token.user_id == user_id:
                token.is_revoked = True
        return count

    async def create_refresh_token(
        self,
        *,
        token: RefreshTokenRecord,
        correlation_id: str,
    ) -> RefreshTokenRecord:
        """Guarda hash de refresh token."""
        self.refresh_tokens_by_hash[token.token_hash_sha256] = token
        self.refresh_tokens_by_id[token.token_id] = token
        return token

    async def get_refresh_token_by_hash(
        self,
        *,
        token_hash_sha256: str,
        correlation_id: str,
    ) -> RefreshTokenRecord | None:
        """Busca refresh token por hash SHA-256."""
        return self.refresh_tokens_by_hash.get(token_hash_sha256)

    async def mark_refresh_token_used(
        self,
        *,
        token_id: str,
        used_at_utc: datetime,
        correlation_id: str,
    ) -> None:
        """Marca token como consumido."""
        token = self.refresh_tokens_by_id[token_id]
        token.is_used = True
        token.used_at_utc = used_at_utc

    async def revoke_token_family(
        self,
        *,
        token_family_id: str,
        reason: str,
        correlation_id: str,
    ) -> None:
        """Revoca familia de tokens y su sesion asociada."""
        for token in self.refresh_tokens_by_id.values():
            if token.token_family_id == token_family_id:
                token.is_revoked = True
        for session in self.sessions.values():
            if session.token_family_id == token_family_id:
                session.revoked = True
                session.revoked_reason = reason

    async def health_check(self, *, correlation_id: str) -> bool:
        """Retorna estado simulado de salud."""
        return self.healthy


class FakeAuditClient(AuditServiceClient):
    """Doble de auditoria que captura eventos emitidos."""

    def __init__(self) -> None:
        self.events: list[AuditEventPayload] = []

    async def emit_event(self, event: AuditEventPayload) -> bool:
        """Registra evento en memoria."""
        self.events.append(event)
        return True

    async def health_check(self, *, correlation_id: str) -> bool:
        """Siempre saludable en pruebas."""
        return True


@pytest.fixture()
def test_context(tmp_path: Path) -> tuple[FastAPI, InMemoryAuthRepository, FakeAuditClient, str]:
    """Crea instancia FastAPI aislada con repositorio y auditoria en memoria."""
    priv_path, pub_path, internal_token, client_secret = _bootstrap_test_env(tmp_path)

    from settings import Settings, get_settings

    get_settings.cache_clear()
    cfg = Settings(
        ENVIRONMENT="test",
        JWT_PRIVATE_KEY_PATH=str(priv_path),
        JWT_PUBLIC_KEY_PATH=str(pub_path),
        DATABASE_SERVICE_URL="https://db.test.local:8004",
        AUDIT_SERVICE_URL="https://audit.test.local:8006",
        INTERNAL_SERVICE_TOKEN=internal_token,
        SERVICE_CLIENT_SECRET=client_secret,
        LOG_FILE_PATH=str(tmp_path / "auth_test.log"),
        ARGON2_TIME_COST=2,
        ARGON2_MEMORY_COST=16384,
        ARGON2_PARALLELISM=1,
        RATE_LIMIT_REQUESTS=25,
        RATE_LIMIT_WINDOW_SECONDS=60,
    )

    from app.main import create_app

    repo = InMemoryAuthRepository()
    audit = FakeAuditClient()
    application = create_app(
        settings=cfg,
        auth_repository_override=repo,
        audit_client_override=audit,
    )
    return application, repo, audit, client_secret


@pytest.fixture()
def client(
    test_context: tuple[FastAPI, InMemoryAuthRepository, FakeAuditClient, str],
) -> TestClient:
    """Cliente HTTP de pruebas con lifespan activo."""
    application, _, _, _ = test_context
    with TestClient(application) as test_client:
        yield test_client
