"""Fixtures compartidos y repositorio en memoria para pruebas de USER_SERVICE_P1."""

from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.domain.entities.user_entities import UserBlock, UserContact, UserProfile
from app.domain.exceptions.user_exceptions import (
    ContactAlreadyExistsError,
    UserAlreadyExistsError,
    UserNotFoundError,
)
from app.domain.repositories.user_repository import UserRepository
from app.domain.value_objects.role import Role
from app.infrastructure.clients.audit_client import AuditEventPayload, AuditServiceClient
from app.utils.datetime_utils import utc_now


def _bootstrap_test_env(tmp_path: Path) -> tuple[RSAPrivateKey, Path, str, str]:
    """Genera llave RSA efimera y secretos de prueba en tiempo de ejecucion."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    pub_path = tmp_path / "test_jwt_public.pem"
    pub_path.write_bytes(pub_pem)

    internal_token = secrets.token_urlsafe(32)
    client_secret = secrets.token_urlsafe(32)

    os.environ["ENVIRONMENT"] = "test"
    os.environ["JWT_PUBLIC_KEY_PATH"] = str(pub_path)
    os.environ["DATABASE_SERVICE_URL"] = "https://db.test.local:8004"
    os.environ["AUDIT_SERVICE_URL"] = "https://audit.test.local:8006"
    os.environ["INTERNAL_SERVICE_TOKEN"] = internal_token
    os.environ["SERVICE_CLIENT_SECRET"] = client_secret
    os.environ["LOG_FILE_PATH"] = str(tmp_path / "user_test.log")
    return private_key, pub_path, internal_token, client_secret


class InMemoryUserRepository(UserRepository):
    """Repositorio en memoria para pruebas unitarias, de integracion y seguridad."""

    def __init__(self) -> None:
        self.users: dict[str, UserProfile] = {}
        self.contacts: dict[tuple[str, str], UserContact] = {}
        self.blocks: dict[tuple[str, str], UserBlock] = {}
        self.healthy: bool = True

    async def create_user(
        self,
        *,
        user_id: str,
        username: str,
        display_name: str,
        email: str,
        bio: str | None,
        privacy_searchable: bool,
        privacy_show_status: bool,
        correlation_id: str,
    ) -> UserProfile:
        """Crea un perfil en memoria validando unicidad."""
        for existing in self.users.values():
            if (
                existing.user_id == user_id
                or existing.username.lower() == username.lower()
                or existing.email.lower() == email.lower()
            ):
                raise UserAlreadyExistsError("Usuario o email duplicado.")
        now = utc_now()
        profile = UserProfile(
            user_id=user_id,
            username=username,
            display_name=display_name,
            email=email,
            bio=bio,
            is_active=True,
            privacy_searchable=privacy_searchable,
            privacy_show_status=privacy_show_status,
            created_at_utc=now,
            updated_at_utc=now,
        )
        self.users[user_id] = profile
        return profile

    async def get_user_by_id(
        self,
        *,
        user_id: str,
        correlation_id: str,
    ) -> UserProfile | None:
        """Obtiene perfil por user_id."""
        return self.users.get(user_id)

    async def update_user(
        self,
        *,
        user_id: str,
        fields: dict[str, object],
        correlation_id: str,
    ) -> UserProfile:
        """Actualiza campos permitidos del perfil."""
        profile = self.users.get(user_id)
        if profile is None:
            raise UserNotFoundError("Usuario no encontrado.")
        for key, value in fields.items():
            if hasattr(profile, key):
                setattr(profile, key, value)
        profile.updated_at_utc = utc_now()
        return profile

    async def search_users(
        self,
        *,
        query: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[UserProfile]:
        """Busca coincidencias parciales por username o display_name."""
        needle = query.lower()
        matches = [
            user
            for user in self.users.values()
            if needle in user.username.lower() or needle in user.display_name.lower()
        ]
        return matches[offset : offset + limit]

    async def add_contact(
        self,
        *,
        owner_user_id: str,
        contact_user_id: str,
        alias_name: str | None,
        correlation_id: str,
    ) -> UserContact:
        """Agrega contacto en memoria."""
        key = (owner_user_id, contact_user_id)
        if key in self.contacts:
            raise ContactAlreadyExistsError("Contacto ya existe.")
        target = self.users.get(contact_user_id)
        if target is None:
            raise UserNotFoundError("Contacto no encontrado.")
        contact = UserContact(
            owner_user_id=owner_user_id,
            contact_user_id=contact_user_id,
            alias_name=alias_name,
            created_at_utc=utc_now(),
            contact_username=target.username,
            contact_display_name=target.display_name,
        )
        self.contacts[key] = contact
        return contact

    async def remove_contact(
        self,
        *,
        owner_user_id: str,
        contact_user_id: str,
        correlation_id: str,
    ) -> bool:
        """Elimina contacto en memoria."""
        return self.contacts.pop((owner_user_id, contact_user_id), None) is not None

    async def list_contacts(
        self,
        *,
        owner_user_id: str,
        correlation_id: str,
    ) -> list[UserContact]:
        """Lista contactos de owner_user_id."""
        return [c for (owner, _), c in self.contacts.items() if owner == owner_user_id]

    async def is_contact(
        self,
        *,
        owner_user_id: str,
        contact_user_id: str,
        correlation_id: str,
    ) -> bool:
        """Verifica relacion de contacto."""
        return (owner_user_id, contact_user_id) in self.contacts

    async def block_user(
        self,
        *,
        blocker_user_id: str,
        blocked_user_id: str,
        reason: str | None,
        correlation_id: str,
    ) -> UserBlock:
        """Registra bloqueo."""
        block = UserBlock(
            blocker_user_id=blocker_user_id,
            blocked_user_id=blocked_user_id,
            reason=reason,
            created_at_utc=utc_now(),
        )
        self.blocks[(blocker_user_id, blocked_user_id)] = block
        return block

    async def unblock_user(
        self,
        *,
        blocker_user_id: str,
        blocked_user_id: str,
        correlation_id: str,
    ) -> bool:
        """Elimina bloqueo."""
        return self.blocks.pop((blocker_user_id, blocked_user_id), None) is not None

    async def is_blocked_between(
        self,
        *,
        user_a_id: str,
        user_b_id: str,
        correlation_id: str,
    ) -> bool:
        """Comprueba bloqueo en ambos sentidos."""
        return (user_a_id, user_b_id) in self.blocks or (user_b_id, user_a_id) in self.blocks

    async def list_blocked_user_ids(
        self,
        *,
        user_id: str,
        correlation_id: str,
    ) -> set[str]:
        """Lista IDs bloqueados en cualquier sentido."""
        blocked: set[str] = set()
        for blocker, target in self.blocks:
            if blocker == user_id:
                blocked.add(target)
            elif target == user_id:
                blocked.add(blocker)
        return blocked

    async def health_check(self, *, correlation_id: str) -> bool:
        """Retorna estado de salud simulado."""
        return self.healthy


class FakeAuditClient(AuditServiceClient):
    """Doble de auditoria que guarda eventos en memoria."""

    def __init__(self) -> None:
        self.events: list[AuditEventPayload] = []

    async def emit_event(self, event: AuditEventPayload) -> bool:
        """Almacena evento para aserciones."""
        self.events.append(event)
        return True

    async def health_check(self, *, correlation_id: str) -> bool:
        """Siempre disponible en pruebas."""
        return True


def make_test_jwt(
    private_key: RSAPrivateKey,
    *,
    user_id: str,
    role: Role = Role.USER,
) -> str:
    """Genera un access token RS256 efimero para pruebas."""
    now = utc_now()
    payload = {
        "iss": "chat_distribuido_p1.auth",
        "aud": "chat_distribuido_p1.api",
        "sub": user_id,
        "role": role.value,
        "jti": str(uuid4()),
        "sid": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=15)).timestamp()),
    }
    return jwt.encode(payload, private_key, algorithm="RS256")


@pytest.fixture()
def test_context(tmp_path: Path) -> dict[str, Any]:
    """Construye la app FastAPI de pruebas con dobles en memoria."""
    private_key, pub_path, internal_token, client_secret = _bootstrap_test_env(tmp_path)

    from settings import Settings, get_settings

    get_settings.cache_clear()
    cfg = Settings(
        ENVIRONMENT="test",
        JWT_PUBLIC_KEY_PATH=str(pub_path),
        DATABASE_SERVICE_URL="https://db.test.local:8004",
        AUDIT_SERVICE_URL="https://audit.test.local:8006",
        INTERNAL_SERVICE_TOKEN=internal_token,
        SERVICE_CLIENT_SECRET=client_secret,
        LOG_FILE_PATH=str(tmp_path / "user_test.log"),
    )

    from app.main import create_app

    repo = InMemoryUserRepository()
    audit = FakeAuditClient()
    application: FastAPI = create_app(
        settings=cfg,
        user_repository_override=repo,
        audit_client_override=audit,
    )
    return {
        "app": application,
        "repo": repo,
        "audit": audit,
        "private_key": private_key,
        "client_secret": client_secret,
    }


@pytest.fixture()
def client(test_context: dict[str, Any]) -> TestClient:
    """Cliente HTTP de pruebas con lifespan activo."""
    with TestClient(test_context["app"]) as test_client:
        yield test_client
