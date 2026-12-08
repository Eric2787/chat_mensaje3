"""Implementacion de AuthRepository delegada a DATABASE_SERVICE_P1 sobre HTTPX."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.domain.entities.auth_entities import (
    AuthSession,
    RefreshTokenRecord,
    UserCredentials,
)
from app.domain.exceptions.auth_exceptions import (
    AuthDomainError,
    UserAlreadyExistsError,
)
from app.domain.repositories.auth_repository import AuthRepository
from app.domain.value_objects.role import Role
from app.infrastructure.clients.database_client import DatabaseHttpClient
from app.utils.datetime_utils import parse_iso_utc


class HttpAuthRepository(AuthRepository):
    """Repositorio que traduce operaciones de autenticacion a llamadas REST internas."""

    def __init__(self, client: DatabaseHttpClient) -> None:
        self._client = client

    @staticmethod
    def _to_credentials(data: dict[str, Any]) -> UserCredentials:
        """Mapea respuesta JSON de DATABASE_SERVICE_P1 a UserCredentials."""
        return UserCredentials(
            user_id=str(data["user_id"]),
            username=str(data["username"]),
            email=str(data.get("email") or ""),
            display_name=str(data.get("display_name") or data["username"]),
            password_hash=str(data["password_hash"]),
            role=Role(str(data["role_name"])),
            failed_attempts=int(data.get("failed_attempts", 0)),
            locked_until_utc=parse_iso_utc(data.get("locked_until_utc")),
            is_enabled=bool(data.get("is_enabled", True)),
            is_active=bool(data.get("is_active", True)),
            password_changed_utc=parse_iso_utc(data.get("password_changed_utc")),
        )

    @staticmethod
    def _to_session(data: dict[str, Any]) -> AuthSession:
        """Mapea respuesta JSON de sesion a AuthSession."""
        created = parse_iso_utc(data["created_at_utc"])
        expires = parse_iso_utc(data["expires_at_utc"])
        last_activity = parse_iso_utc(data["last_activity_utc"])
        assert created is not None and expires is not None and last_activity is not None
        return AuthSession(
            session_id=str(data["session_id"]),
            user_id=str(data["user_id"]),
            token_family_id=str(data["token_family_id"]),
            source_ip=str(data["source_ip"]),
            user_agent=str(data.get("user_agent") or ""),
            revoked=bool(data.get("revoked", False)),
            revoked_reason=data.get("revoked_reason"),
            created_at_utc=created,
            expires_at_utc=expires,
            last_activity_utc=last_activity,
        )

    @staticmethod
    def _to_refresh_token(data: dict[str, Any]) -> RefreshTokenRecord:
        """Mapea respuesta JSON de refresh token a RefreshTokenRecord."""
        issued = parse_iso_utc(data["issued_at_utc"])
        expires = parse_iso_utc(data["expires_at_utc"])
        assert issued is not None and expires is not None
        return RefreshTokenRecord(
            token_id=str(data["token_id"]),
            session_id=str(data["session_id"]),
            user_id=str(data["user_id"]),
            token_family_id=str(data["token_family_id"]),
            token_hash_sha256=str(data["token_hash_sha256"]),
            parent_token_id=data.get("parent_token_id"),
            is_used=bool(data.get("is_used", False)),
            is_revoked=bool(data.get("is_revoked", False)),
            issued_at_utc=issued,
            expires_at_utc=expires,
            used_at_utc=parse_iso_utc(data.get("used_at_utc")),
        )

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
        """Crea usuario en /internal/v1/db/users y credenciales en /internal/v1/db/auth/credentials."""
        user_resp = await self._client.request(
            "POST",
            "/internal/v1/db/users",
            correlation_id=correlation_id,
            json_body={
                "user_id": user_id,
                "username": username,
                "display_name": display_name,
                "email": email,
                "privacy_searchable": True,
                "privacy_show_status": True,
            },
        )
        if user_resp.status_code == 409:
            raise UserAlreadyExistsError("El nombre de usuario o correo ya se encuentra registrado.")
        if user_resp.status_code >= 400:
            raise AuthDomainError(
                "No fue posible registrar el usuario.",
                code="REGISTRATION_FAILED",
                status_code=user_resp.status_code,
            )

        cred_resp = await self._client.request(
            "POST",
            "/internal/v1/db/auth/credentials",
            correlation_id=correlation_id,
            json_body={
                "user_id": user_id,
                "password_hash": password_hash,
                "role_name": role.value,
                "is_enabled": True,
            },
        )
        if cred_resp.status_code == 409:
            raise UserAlreadyExistsError("El nombre de usuario o correo ya se encuentra registrado.")
        if cred_resp.status_code >= 400:
            raise AuthDomainError(
                "No fue posible registrar el usuario.",
                code="REGISTRATION_FAILED",
                status_code=cred_resp.status_code,
            )

        merged = dict(cred_resp.json())
        merged.setdefault("email", email)
        merged.setdefault("display_name", display_name)
        return self._to_credentials(merged)

    async def get_credentials_by_username(
        self,
        *,
        username: str,
        correlation_id: str,
    ) -> UserCredentials | None:
        """Consulta credenciales por username."""
        response = await self._client.request(
            "GET",
            f"/internal/v1/db/auth/credentials/by-username/{username}",
            correlation_id=correlation_id,
        )
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise AuthDomainError(
                "Error consultando credenciales.",
                code="CREDENTIALS_LOOKUP_FAILED",
                status_code=response.status_code,
            )
        return self._to_credentials(response.json())

    async def get_credentials_by_user_id(
        self,
        *,
        user_id: str,
        correlation_id: str,
    ) -> UserCredentials | None:
        """Consulta credenciales por user_id."""
        response = await self._client.request(
            "GET",
            f"/internal/v1/db/auth/credentials/{user_id}",
            correlation_id=correlation_id,
        )
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise AuthDomainError(
                "Error consultando credenciales por ID.",
                code="CREDENTIALS_LOOKUP_FAILED",
                status_code=response.status_code,
            )
        return self._to_credentials(response.json())

    async def update_login_state(
        self,
        *,
        user_id: str,
        failed_attempts: int,
        locked_until_utc: datetime | None,
        correlation_id: str,
    ) -> None:
        """Actualiza contador de intentos fallidos y bloqueo."""
        response = await self._client.request(
            "PATCH",
            f"/internal/v1/db/auth/credentials/{user_id}/login-state",
            correlation_id=correlation_id,
            json_body={
                "failed_attempts": failed_attempts,
                "locked_until_utc": locked_until_utc.isoformat() if locked_until_utc else None,
            },
        )
        if response.status_code >= 400:
            raise AuthDomainError(
                "No se pudo actualizar estado de login.",
                code="LOGIN_STATE_UPDATE_FAILED",
                status_code=response.status_code,
            )

    async def update_password_hash(
        self,
        *,
        user_id: str,
        password_hash: str,
        changed_at_utc: datetime,
        correlation_id: str,
    ) -> None:
        """Actualiza hash de contrasena del usuario."""
        response = await self._client.request(
            "PATCH",
            f"/internal/v1/db/auth/credentials/{user_id}/password",
            correlation_id=correlation_id,
            json_body={
                "password_hash": password_hash,
                "password_changed_utc": changed_at_utc.isoformat(),
            },
        )
        if response.status_code >= 400:
            raise AuthDomainError(
                "No se pudo actualizar la contrasena.",
                code="PASSWORD_UPDATE_FAILED",
                status_code=response.status_code,
            )

    async def create_session(
        self,
        *,
        session: AuthSession,
        correlation_id: str,
    ) -> AuthSession:
        """Crea sesion en DATABASE_SERVICE_P1."""
        response = await self._client.request(
            "POST",
            "/internal/v1/db/auth/sessions",
            correlation_id=correlation_id,
            json_body={
                "session_id": session.session_id,
                "user_id": session.user_id,
                "token_family_id": session.token_family_id,
                "source_ip": session.source_ip,
                "user_agent": session.user_agent,
                "revoked": session.revoked,
                "revoked_reason": session.revoked_reason,
                "created_at_utc": session.created_at_utc.isoformat(),
                "expires_at_utc": session.expires_at_utc.isoformat(),
                "last_activity_utc": session.last_activity_utc.isoformat(),
            },
        )
        if response.status_code >= 400:
            raise AuthDomainError(
                "No se pudo crear la sesion.",
                code="SESSION_CREATE_FAILED",
                status_code=response.status_code,
            )
        return self._to_session(response.json())

    async def get_session(
        self,
        *,
        session_id: str,
        correlation_id: str,
    ) -> AuthSession | None:
        """Obtiene una sesion por ID."""
        response = await self._client.request(
            "GET",
            f"/internal/v1/db/auth/sessions/{session_id}",
            correlation_id=correlation_id,
        )
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise AuthDomainError(
                "Error consultando sesion.",
                code="SESSION_LOOKUP_FAILED",
                status_code=response.status_code,
            )
        return self._to_session(response.json())

    async def revoke_session(
        self,
        *,
        session_id: str,
        reason: str,
        correlation_id: str,
    ) -> None:
        """Revoca una sesion y sus refresh tokens asociados."""
        response = await self._client.request(
            "POST",
            f"/internal/v1/db/auth/sessions/{session_id}/revoke",
            correlation_id=correlation_id,
            json_body={"reason": reason},
            idempotent_override=True,
        )
        if response.status_code >= 400 and response.status_code != 404:
            raise AuthDomainError(
                "Error revocando la sesion.",
                code="SESSION_REVOKE_FAILED",
                status_code=response.status_code,
            )

    async def revoke_all_user_sessions(
        self,
        *,
        user_id: str,
        reason: str,
        correlation_id: str,
    ) -> int:
        """Revoca todas las sesiones del usuario."""
        response = await self._client.request(
            "POST",
            f"/internal/v1/db/auth/sessions/revoke-all/{user_id}",
            correlation_id=correlation_id,
            json_body={"reason": reason},
            idempotent_override=True,
        )
        if response.status_code >= 400:
            raise AuthDomainError(
                "Error revocando todas las sesiones del usuario.",
                code="REVOKE_ALL_FAILED",
                status_code=response.status_code,
            )
        payload = response.json()
        return int(payload.get("affected_count", payload.get("revoked_count", 0)))

    async def create_refresh_token(
        self,
        *,
        token: RefreshTokenRecord,
        correlation_id: str,
    ) -> RefreshTokenRecord:
        """Almacena un nuevo refresh token (hash SHA-256)."""
        response = await self._client.request(
            "POST",
            "/internal/v1/db/auth/refresh-tokens",
            correlation_id=correlation_id,
            json_body={
                "token_id": token.token_id,
                "session_id": token.session_id,
                "user_id": token.user_id,
                "token_family_id": token.token_family_id,
                "token_hash_sha256": token.token_hash_sha256,
                "parent_token_id": token.parent_token_id,
                "is_used": token.is_used,
                "is_revoked": token.is_revoked,
                "issued_at_utc": token.issued_at_utc.isoformat(),
                "expires_at_utc": token.expires_at_utc.isoformat(),
                "used_at_utc": token.used_at_utc.isoformat() if token.used_at_utc else None,
            },
        )
        if response.status_code >= 400:
            raise AuthDomainError(
                "No se pudo persistir el refresh token.",
                code="REFRESH_TOKEN_CREATE_FAILED",
                status_code=response.status_code,
            )
        return self._to_refresh_token(response.json())

    async def get_refresh_token_by_hash(
        self,
        *,
        token_hash_sha256: str,
        correlation_id: str,
    ) -> RefreshTokenRecord | None:
        """Busca un refresh token por hash SHA-256."""
        response = await self._client.request(
            "GET",
            f"/internal/v1/db/auth/refresh-tokens/by-hash/{token_hash_sha256}",
            correlation_id=correlation_id,
        )
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise AuthDomainError(
                "Error consultando refresh token.",
                code="REFRESH_TOKEN_LOOKUP_FAILED",
                status_code=response.status_code,
            )
        return self._to_refresh_token(response.json())

    async def mark_refresh_token_used(
        self,
        *,
        token_id: str,
        used_at_utc: datetime,
        correlation_id: str,
    ) -> None:
        """Marca el refresh token como usado."""
        response = await self._client.request(
            "POST",
            f"/internal/v1/db/auth/refresh-tokens/{token_id}/mark-used",
            correlation_id=correlation_id,
            json_body={"used_at_utc": used_at_utc.isoformat()},
            idempotent_override=True,
        )
        if response.status_code >= 400:
            raise AuthDomainError(
                "Error marcando refresh token como usado.",
                code="REFRESH_TOKEN_UPDATE_FAILED",
                status_code=response.status_code,
            )

    async def revoke_token_family(
        self,
        *,
        token_family_id: str,
        reason: str,
        correlation_id: str,
    ) -> None:
        """Revoca toda la familia de tokens ante deteccion de reuso."""
        response = await self._client.request(
            "POST",
            f"/internal/v1/db/auth/refresh-tokens/revoke-family/{token_family_id}",
            correlation_id=correlation_id,
            json_body={"reason": reason},
            idempotent_override=True,
        )
        if response.status_code >= 400:
            raise AuthDomainError(
                "Error revocando familia de tokens.",
                code="TOKEN_FAMILY_REVOKE_FAILED",
                status_code=response.status_code,
            )

    async def health_check(self, *, correlation_id: str) -> bool:
        """Verifica estado de salud de DATABASE_SERVICE_P1."""
        try:
            response = await self._client.request(
                "GET",
                "/health/ready",
                correlation_id=correlation_id,
            )
            return response.status_code == 200
        except Exception:
            return False
