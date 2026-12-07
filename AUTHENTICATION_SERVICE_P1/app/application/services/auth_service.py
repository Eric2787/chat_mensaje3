"""Servicio de aplicacion con la logica de autenticacion, sesiones y tokens."""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

from app.application.commands.auth_commands import (
    ChangePasswordCommand,
    LoginCommand,
    LogoutAllCommand,
    LogoutCommand,
    RefreshTokenCommand,
    RegisterCommand,
)
from app.application.queries.introspect_query import IntrospectTokenQuery
from app.domain.entities.auth_entities import (
    AuthSession,
    RefreshTokenRecord,
    TokenPair,
)
from app.domain.exceptions.auth_exceptions import (
    AccountLockedError,
    AuthDomainError,
    InvalidCredentialsError,
    RateLimitExceededError,
    RefreshTokenReuseDetectedError,
    TokenExpiredOrInvalidError,
    UserDisabledError,
)
from app.domain.repositories.auth_repository import AuthRepository
from app.domain.value_objects.role import Role
from app.infrastructure.clients.audit_client import AuditEventPayload, AuditServiceClient
from app.schemas.auth_schemas import IntrospectResponse
from app.security.jwt_provider import RS256JwtProvider
from app.security.password_hasher import Argon2PasswordService
from app.security.rate_limiter import SlidingWindowRateLimiter
from app.security.token_generator import generate_opaque_refresh_token, hash_refresh_token
from app.utils.datetime_utils import utc_now
from app.utils.metrics import AUTH_LOGIN_ATTEMPTS_TOTAL, AUTH_TOKEN_OPERATIONS_TOTAL


class AuthenticationService:
    """Orquesta casos de uso de registro, login, rotacion, revocacion e introspeccion."""

    def __init__(
        self,
        *,
        repository: AuthRepository,
        audit_client: AuditServiceClient,
        password_hasher: Argon2PasswordService,
        jwt_provider: RS256JwtProvider | None = None,
        rate_limiter: SlidingWindowRateLimiter,
        max_failed_attempts: int = 5,
        lockout_minutes: int = 15,
        refresh_token_expire_days: int = 7,
    ) -> None:
        self._repository = repository
        self._audit_client = audit_client
        self._password_hasher = password_hasher
        self._jwt_provider = jwt_provider
        self._rate_limiter = rate_limiter
        self._max_failed_attempts = max_failed_attempts
        self._lockout_minutes = lockout_minutes
        self._refresh_expire_days = refresh_token_expire_days

    async def register(self, command: RegisterCommand) -> tuple[str, str, Role]:
        """Registra un usuario nuevo con rol USER y hash Argon2id."""
        user_id = str(uuid4())
        password_hash = self._password_hasher.hash_password(command.password)
        credentials = await self._repository.create_user_with_credentials(
            user_id=user_id,
            username=command.username,
            display_name=command.display_name,
            email=command.email,
            password_hash=password_hash,
            role=Role.USER,
            correlation_id=command.correlation_id,
        )
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=credentials.user_id,
                actor_type="USER",
                action="AUTH_USER_REGISTERED",
                resource_type="AUTH_CREDENTIALS",
                resource_id=credentials.user_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
                metadata={"username": credentials.username, "role": credentials.role.value},
            )
        )
        return credentials.user_id, credentials.username, credentials.role

    async def login(self, command: LoginCommand) -> TokenPair:
        """Autentica credenciales, aplica lockout/rate-limit y emite sesion + tokens."""
        rate_key = f"login:{command.source_ip}:{command.username.lower()}"
        allowed, retry_after = await self._rate_limiter.check_and_consume(rate_key)
        if not allowed:
            AUTH_LOGIN_ATTEMPTS_TOTAL.labels(result="rate_limited").inc()
            await self._audit_client.emit_event(
                AuditEventPayload(
                    actor_id=command.username,
                    actor_type="USER",
                    action="AUTH_LOGIN_RATE_LIMITED",
                    resource_type="AUTH_SESSION",
                    resource_id="none",
                    source_ip=command.source_ip,
                    result="DENIED",
                    correlation_id=command.correlation_id,
                    metadata={"retry_after_seconds": retry_after},
                )
            )
            raise RateLimitExceededError(
                f"Demasiados intentos de autenticacion. Reintente en {retry_after} segundos."
            )

        now = utc_now()
        creds = await self._repository.get_credentials_by_username(
            username=command.username,
            correlation_id=command.correlation_id,
        )
        if creds is None:
            AUTH_LOGIN_ATTEMPTS_TOTAL.labels(result="invalid_credentials").inc()
            await self._audit_client.emit_event(
                AuditEventPayload(
                    actor_id=command.username,
                    actor_type="USER",
                    action="AUTH_LOGIN_FAILED",
                    resource_type="AUTH_CREDENTIALS",
                    resource_id="unknown",
                    source_ip=command.source_ip,
                    result="FAILURE",
                    correlation_id=command.correlation_id,
                    metadata={"reason": "USER_NOT_FOUND"},
                )
            )
            raise InvalidCredentialsError("Credenciales invalidas.")

        if not creds.is_enabled or not creds.is_active:
            AUTH_LOGIN_ATTEMPTS_TOTAL.labels(result="account_disabled").inc()
            await self._audit_client.emit_event(
                AuditEventPayload(
                    actor_id=creds.user_id,
                    actor_type="USER",
                    action="AUTH_LOGIN_DISABLED",
                    resource_type="AUTH_CREDENTIALS",
                    resource_id=creds.user_id,
                    source_ip=command.source_ip,
                    result="DENIED",
                    correlation_id=command.correlation_id,
                )
            )
            raise UserDisabledError("La cuenta de usuario se encuentra deshabilitada.")

        if creds.locked_until_utc is not None and creds.locked_until_utc > now:
            AUTH_LOGIN_ATTEMPTS_TOTAL.labels(result="account_locked").inc()
            await self._audit_client.emit_event(
                AuditEventPayload(
                    actor_id=creds.user_id,
                    actor_type="USER",
                    action="AUTH_LOGIN_LOCKED",
                    resource_type="AUTH_CREDENTIALS",
                    resource_id=creds.user_id,
                    source_ip=command.source_ip,
                    result="DENIED",
                    correlation_id=command.correlation_id,
                    metadata={"locked_until_utc": creds.locked_until_utc.isoformat()},
                )
            )
            raise AccountLockedError(
                "Cuenta bloqueada temporalmente por exceder intentos fallidos."
            )

        if not self._password_hasher.verify_password(creds.password_hash, command.password):
            new_failed = creds.failed_attempts + 1
            locked_until = (
                now + timedelta(minutes=self._lockout_minutes)
                if new_failed >= self._max_failed_attempts
                else None
            )
            await self._repository.update_login_state(
                user_id=creds.user_id,
                failed_attempts=new_failed,
                locked_until_utc=locked_until,
                correlation_id=command.correlation_id,
            )
            result_label = "account_locked" if locked_until else "invalid_credentials"
            AUTH_LOGIN_ATTEMPTS_TOTAL.labels(result=result_label).inc()
            await self._audit_client.emit_event(
                AuditEventPayload(
                    actor_id=creds.user_id,
                    actor_type="USER",
                    action="AUTH_LOGIN_FAILED",
                    resource_type="AUTH_CREDENTIALS",
                    resource_id=creds.user_id,
                    source_ip=command.source_ip,
                    result="FAILURE",
                    correlation_id=command.correlation_id,
                    metadata={
                        "failed_attempts": new_failed,
                        "locked": locked_until is not None,
                    },
                )
            )
            if locked_until is not None:
                raise AccountLockedError(
                    "Cuenta bloqueada temporalmente por exceder intentos fallidos."
                )
            raise InvalidCredentialsError("Credenciales invalidas.")

        if creds.failed_attempts > 0 or creds.locked_until_utc is not None:
            await self._repository.update_login_state(
                user_id=creds.user_id,
                failed_attempts=0,
                locked_until_utc=None,
                correlation_id=command.correlation_id,
            )

        if self._password_hasher.needs_rehash(creds.password_hash):
            new_hash = self._password_hasher.hash_password(command.password)
            await self._repository.update_password_hash(
                user_id=creds.user_id,
                password_hash=new_hash,
                changed_at_utc=now,
                correlation_id=command.correlation_id,
            )

        session_id = str(uuid4())
        token_family_id = str(uuid4())
        refresh_expires = now + timedelta(days=self._refresh_expire_days)

        session = AuthSession(
            session_id=session_id,
            user_id=creds.user_id,
            token_family_id=token_family_id,
            source_ip=command.source_ip,
            user_agent=command.user_agent[:256],
            revoked=False,
            revoked_reason=None,
            created_at_utc=now,
            expires_at_utc=refresh_expires,
            last_activity_utc=now,
        )
        await self._repository.create_session(session=session, correlation_id=command.correlation_id)

        if self._jwt_provider is not None:
            raw_refresh_token = generate_opaque_refresh_token()
            refresh_record = RefreshTokenRecord(
                token_id=str(uuid4()),
                session_id=session_id,
                user_id=creds.user_id,
                token_family_id=token_family_id,
                token_hash_sha256=hash_refresh_token(raw_refresh_token),
                parent_token_id=None,
                is_used=False,
                is_revoked=False,
                issued_at_utc=now,
                expires_at_utc=refresh_expires,
                used_at_utc=None,
            )
            await self._repository.create_refresh_token(
                token=refresh_record,
                correlation_id=command.correlation_id,
            )

            access_token, expires_in, _ = self._jwt_provider.create_access_token(
                user_id=creds.user_id,
                role=creds.role,
                session_id=session_id,
            )
            token_type = "Bearer"
        else:
            raw_refresh_token = ""
            access_token = ""
            expires_in = 0
            token_type = "none"

        AUTH_LOGIN_ATTEMPTS_TOTAL.labels(result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=creds.user_id,
                actor_type="USER",
                action="AUTH_LOGIN_SUCCESS",
                resource_type="AUTH_SESSION",
                resource_id=session_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
                metadata={"token_family_id": token_family_id, "role": creds.role.value},
            )
        )
        return TokenPair(
            access_token=access_token,
            refresh_token=raw_refresh_token,
            token_type=token_type,
            expires_in=expires_in,
            session_id=session_id,
            user_id=creds.user_id,
            role=creds.role,
        )

    async def refresh(self, command: RefreshTokenCommand) -> TokenPair:
        """Rota un refresh token valido o revoca toda la familia ante reuso."""
        now = utc_now()
        token_hash = hash_refresh_token(command.refresh_token)
        record = await self._repository.get_refresh_token_by_hash(
            token_hash_sha256=token_hash,
            correlation_id=command.correlation_id,
        )
        if record is None:
            AUTH_TOKEN_OPERATIONS_TOTAL.labels(operation="refresh", result="not_found").inc()
            raise TokenExpiredOrInvalidError("Refresh token invalido o inexistente.")

        if record.is_used or record.is_revoked:
            await self._repository.revoke_token_family(
                token_family_id=record.token_family_id,
                reason="REFRESH_TOKEN_REUSE_DETECTED",
                correlation_id=command.correlation_id,
            )
            AUTH_TOKEN_OPERATIONS_TOTAL.labels(operation="refresh", result="reuse_detected").inc()
            await self._audit_client.emit_event(
                AuditEventPayload(
                    actor_id=record.user_id,
                    actor_type="USER",
                    action="AUTH_REFRESH_TOKEN_REUSE_DETECTED",
                    resource_type="AUTH_REFRESH_TOKEN",
                    resource_id=record.token_id,
                    source_ip=command.source_ip,
                    result="DENIED",
                    correlation_id=command.correlation_id,
                    metadata={"token_family_id": record.token_family_id},
                )
            )
            raise RefreshTokenReuseDetectedError(
                "Reuso de refresh token detectado; toda la familia de tokens fue revocada."
            )

        if record.expires_at_utc <= now:
            AUTH_TOKEN_OPERATIONS_TOTAL.labels(operation="refresh", result="expired").inc()
            raise TokenExpiredOrInvalidError("Refresh token expirado.")

        session = await self._repository.get_session(
            session_id=record.session_id,
            correlation_id=command.correlation_id,
        )
        if session is None or session.revoked or session.expires_at_utc <= now:
            await self._repository.revoke_token_family(
                token_family_id=record.token_family_id,
                reason="SESSION_INVALID_OR_REVOKED",
                correlation_id=command.correlation_id,
            )
            AUTH_TOKEN_OPERATIONS_TOTAL.labels(operation="refresh", result="session_revoked").inc()
            raise TokenExpiredOrInvalidError("La sesion asociada ya no es valida.")

        creds = await self._repository.get_credentials_by_user_id(
            user_id=record.user_id,
            correlation_id=command.correlation_id,
        )
        if creds is None or not creds.is_enabled or not creds.is_active:
            await self._repository.revoke_token_family(
                token_family_id=record.token_family_id,
                reason="ACCOUNT_DISABLED",
                correlation_id=command.correlation_id,
            )
            raise UserDisabledError("La cuenta de usuario se encuentra deshabilitada.")

        await self._repository.mark_refresh_token_used(
            token_id=record.token_id,
            used_at_utc=now,
            correlation_id=command.correlation_id,
        )

        new_raw_refresh = generate_opaque_refresh_token()
        new_refresh_record = RefreshTokenRecord(
            token_id=str(uuid4()),
            session_id=record.session_id,
            user_id=record.user_id,
            token_family_id=record.token_family_id,
            token_hash_sha256=hash_refresh_token(new_raw_refresh),
            parent_token_id=record.token_id,
            is_used=False,
            is_revoked=False,
            issued_at_utc=now,
            expires_at_utc=now + timedelta(days=self._refresh_expire_days),
            used_at_utc=None,
        )
        await self._repository.create_refresh_token(
            token=new_refresh_record,
            correlation_id=command.correlation_id,
        )

        access_token, expires_in, _ = self._jwt_provider.create_access_token(
            user_id=creds.user_id,
            role=creds.role,
            session_id=record.session_id,
        )
        AUTH_TOKEN_OPERATIONS_TOTAL.labels(operation="refresh", result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=creds.user_id,
                actor_type="USER",
                action="AUTH_TOKEN_REFRESHED",
                resource_type="AUTH_SESSION",
                resource_id=record.session_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
                metadata={"token_family_id": record.token_family_id},
            )
        )
        return TokenPair(
            access_token=access_token,
            refresh_token=new_raw_refresh,
            token_type="Bearer",
            expires_in=expires_in,
            session_id=record.session_id,
            user_id=creds.user_id,
            role=creds.role,
        )

    async def logout(self, command: LogoutCommand) -> None:
        """Revoca la sesion actual y su familia asociada si aplica."""
        await self._repository.revoke_session(
            session_id=command.session_id,
            reason="USER_LOGOUT",
            correlation_id=command.correlation_id,
        )
        if command.refresh_token:
            record = await self._repository.get_refresh_token_by_hash(
                token_hash_sha256=hash_refresh_token(command.refresh_token),
                correlation_id=command.correlation_id,
            )
            if record is not None and record.user_id == command.user_id:
                await self._repository.revoke_token_family(
                    token_family_id=record.token_family_id,
                    reason="USER_LOGOUT",
                    correlation_id=command.correlation_id,
                )

        AUTH_TOKEN_OPERATIONS_TOTAL.labels(operation="logout", result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=command.user_id,
                actor_type="USER",
                action="AUTH_LOGOUT",
                resource_type="AUTH_SESSION",
                resource_id=command.session_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
            )
        )

    async def logout_all(self, command: LogoutAllCommand) -> int:
        """Revoca todas las sesiones activas del usuario autenticado."""
        revoked_count = await self._repository.revoke_all_user_sessions(
            user_id=command.user_id,
            reason="USER_LOGOUT_ALL",
            correlation_id=command.correlation_id,
        )
        AUTH_TOKEN_OPERATIONS_TOTAL.labels(operation="logout_all", result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=command.user_id,
                actor_type="USER",
                action="AUTH_LOGOUT_ALL",
                resource_type="AUTH_SESSION",
                resource_id=command.user_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
                metadata={"revoked_sessions": revoked_count},
            )
        )
        return revoked_count

    async def change_password(self, command: ChangePasswordCommand) -> None:
        """Cambia la contrasena actual tras validarla y revoca sesiones activas."""
        creds = await self._repository.get_credentials_by_user_id(
            user_id=command.user_id,
            correlation_id=command.correlation_id,
        )
        if creds is None:
            raise InvalidCredentialsError("Credenciales no encontradas.")

        if not self._password_hasher.verify_password(creds.password_hash, command.current_password):
            await self._audit_client.emit_event(
                AuditEventPayload(
                    actor_id=command.user_id,
                    actor_type="USER",
                    action="AUTH_PASSWORD_CHANGE_FAILED",
                    resource_type="AUTH_CREDENTIALS",
                    resource_id=command.user_id,
                    source_ip=command.source_ip,
                    result="FAILURE",
                    correlation_id=command.correlation_id,
                )
            )
            raise InvalidCredentialsError("La contrasena actual es incorrecta.")

        if command.current_password == command.new_password:
            raise AuthDomainError(
                "La nueva contrasena debe ser diferente a la actual.",
                code="PASSWORD_REUSE_NOT_ALLOWED",
                status_code=400,
            )

        now = utc_now()
        new_hash = self._password_hasher.hash_password(command.new_password)
        await self._repository.update_password_hash(
            user_id=command.user_id,
            password_hash=new_hash,
            changed_at_utc=now,
            correlation_id=command.correlation_id,
        )
        await self._repository.revoke_all_user_sessions(
            user_id=command.user_id,
            reason="PASSWORD_CHANGED",
            correlation_id=command.correlation_id,
        )
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=command.user_id,
                actor_type="USER",
                action="AUTH_PASSWORD_CHANGED",
                resource_type="AUTH_CREDENTIALS",
                resource_id=command.user_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
            )
        )

    async def introspect(self, query: IntrospectTokenQuery) -> IntrospectResponse:
        """Valida firma RS256, vigencia y estado activo de la sesion."""
        if self._jwt_provider is None:
            return IntrospectResponse(active=False)
        try:
            claims = self._jwt_provider.verify_access_token(query.token)
        except TokenExpiredOrInvalidError:
            AUTH_TOKEN_OPERATIONS_TOTAL.labels(operation="introspect", result="inactive").inc()
            return IntrospectResponse(active=False)

        session = await self._repository.get_session(
            session_id=claims.sid,
            correlation_id=query.correlation_id,
        )
        if session is None or session.revoked or session.expires_at_utc <= utc_now():
            AUTH_TOKEN_OPERATIONS_TOTAL.labels(operation="introspect", result="revoked").inc()
            return IntrospectResponse(active=False)

        AUTH_TOKEN_OPERATIONS_TOTAL.labels(operation="introspect", result="active").inc()
        return IntrospectResponse(
            active=True,
            sub=claims.sub,
            role=claims.role.value,
            sid=claims.sid,
            jti=claims.jti,
            iss=claims.iss,
            aud=claims.aud,
            exp=claims.exp,
            iat=claims.iat,
        )
